"""AyurSutra Model 1 (Prakriti ANN) — Portable College Linux GPU Training Script.

Implements PRD Phase 2 & Phase 5 Model 1 Protocol:
- Strict zero-PII allow-list (only q001..qNNN from matching form_*.json)
- Consent & label_source validation (DOCTOR_INDEPENDENT unless --allow-exception)
- Data Quality Report (missing-answer rate, straight-lining, class balance, form_version purity)
- Configurable minimum record/class floor (--min-rows 300 --min-per-class 50)
- Patient-level stratified split (train/val/sealed-test) with fixed seed
- Single-use sealed test set enforcement via sealed_test_access.json
- Honest baselines (Majority Class, Logistic Regression) on the exact same split
- 2-hidden-layer PyTorch MLP with Dropout + validation temperature scaling
- Per-question gradient x input attribution (top-3 contributing questions)
- Dual-type margin & low-confidence abstention
- Immutable artifact export with SHA-256 manifest.json (status: PENDING_CLINICAL_APPROVAL)
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import random
import subprocess
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import torch
import torch.nn as nn
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, confusion_matrix, f1_score, recall_score
from sklearn.model_selection import StratifiedKFold, train_test_split
from torch.utils.data import DataLoader, TensorDataset

DOSHA_CLASSES = ["VATA", "PITTA", "KAPHA"]
LOW_CONFIDENCE_MSG = "Not enough confidence — use clinical assessment"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


class PrakritiMLP(nn.Module):
    """2-hidden-layer MLP with Dropout for calibrated Prakriti classification."""

    def __init__(self, input_dim: int, hidden1: int = 128, hidden2: int = 64, dropout: float = 0.25, num_classes: int = 3):
        super().__init__()
        self.net = nn.Sequential(
            nn.Linear(input_dim, hidden1),
            nn.ReLU(),
            nn.Dropout(dropout),
            nn.Linear(hidden1, hidden2),
            nn.ReLU(),
            nn.Dropout(dropout),
            nn.Linear(hidden2, num_classes),
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.net(x)


def compute_ece(probs: np.ndarray, labels: np.ndarray, n_bins: int = 10) -> float:
    """Compute Expected Calibration Error (ECE)."""
    confidences = probs.max(axis=1)
    preds = probs.argmax(axis=1)
    accuracies = (preds == labels).astype(float)
    bins = np.linspace(0.0, 1.0, n_bins + 1)
    ece = 0.0
    n = len(labels)
    for i in range(n_bins):
        mask = (confidences > bins[i]) & (confidences <= bins[i + 1]) if i > 0 else (confidences >= bins[i]) & (confidences <= bins[i + 1])
        if np.any(mask):
            ece += (np.sum(mask) / n) * abs(float(np.mean(accuracies[mask])) - float(np.mean(confidences[mask])))
    return round(float(ece), 4)


def fit_temperature(logits: np.ndarray, labels: np.ndarray) -> float:
    """Fit scalar temperature T > 0 on validation logits by minimizing NLL."""
    logits_t = torch.tensor(logits, dtype=torch.float32)
    labels_t = torch.tensor(labels, dtype=torch.long)
    best_t = 1.0
    best_nll = float("inf")
    criterion = nn.CrossEntropyLoss()
    for t in np.linspace(0.4, 3.0, 131):
        with torch.no_grad():
            nll = float(criterion(logits_t / float(t), labels_t).item())
        if nll < best_nll:
            best_nll = nll
            best_t = float(t)
    return round(best_t, 4)


def encode_dataframe(df: pd.DataFrame, question_codes: list[str], option_vocab: dict[str, list[str]]) -> tuple[np.ndarray, list[tuple[str, str]]]:
    """One-hot encode strictly q001..qNNN answers into float32 feature matrix."""
    slices: list[tuple[str, str]] = []
    cols: list[np.ndarray] = []
    for q in question_codes:
        opts = option_vocab[q]
        series = df[q].fillna("").astype(str).str.strip().str.upper()
        for opt in opts:
            cols.append((series == opt.upper()).astype(np.float32).to_numpy())
            slices.append((q, opt))
    X = np.stack(cols, axis=1) if cols else np.zeros((len(df), 0), dtype=np.float32)
    return X, slices


def build_quality_report(df_raw: pd.DataFrame, df_clean: pd.DataFrame, question_codes: list[str], expected_form_version: str) -> dict[str, Any]:
    missing_per_q = {}
    total_missing_cells = 0
    for q in question_codes:
        m = int(df_clean[q].isna().sum() + (df_clean[q].astype(str).str.strip() == "").sum())
        missing_per_q[q] = round(m / max(len(df_clean), 1), 4)
        total_missing_cells += m

    row_missing = df_clean[question_codes].apply(lambda r: sum(pd.isna(v) or str(v).strip() == "" for v in r), axis=1)
    straight_line = int(df_clean[question_codes].apply(lambda r: len({str(v).strip().upper() for v in r if pd.notna(v) and str(v).strip() != ""}) == 1, axis=1).sum())
    dup_count = int(len(df_raw) - len(df_raw.drop_duplicates(subset=["record_id"])))
    form_versions = sorted(df_clean["form_version"].dropna().astype(str).unique().tolist())

    return {
        "raw_row_count": int(len(df_raw)),
        "clean_row_count": int(len(df_clean)),
        "duplicate_record_ids_removed": dup_count,
        "form_versions": form_versions,
        "form_version_pure": form_versions == [expected_form_version],
        "overall_missing_rate": round(total_missing_cells / max(len(df_clean) * len(question_codes), 1), 4),
        "rows_with_gt20pct_missing": int((row_missing > 0.2 * len(question_codes)).sum()),
        "straight_line_count": straight_line,
        "class_balance": dict(Counter(df_clean["label_primary"].astype(str).str.upper())),
        "missing_rate_per_question": missing_per_q,
    }


def compute_attributions(
    model: PrakritiMLP,
    x_row: np.ndarray,
    pred_class_idx: int,
    slices: list[tuple[str, str]],
    question_labels: dict[str, str],
    device: torch.device,
) -> list[dict[str, Any]]:
    """Compute gradient x input attribution aggregated per question code and return top 3."""
    model.eval()
    x_t = torch.tensor(x_row[None, :], dtype=torch.float32, device=device, requires_grad=True)
    logits = model(x_t)
    score = logits[0, pred_class_idx]
    model.zero_grad()
    score.backward()
    grad_x_inp = (x_t.grad[0] * x_t[0]).detach().cpu().numpy()

    q_scores: dict[str, float] = {}
    q_answers: dict[str, str] = {}
    for idx, (q_code, opt_code) in enumerate(slices):
        val = float(grad_x_inp[idx])
        q_scores[q_code] = q_scores.get(q_code, 0.0) + val
        if x_row[idx] > 0.5:
            q_answers[q_code] = opt_code

    ranked = sorted(q_scores.items(), key=lambda kv: abs(kv[1]), reverse=True)[:3]
    return [
        {
            "question_code": q,
            "question_label": question_labels.get(q, q),
            "answer": q_answers.get(q, ""),
            "contribution": round(score_val, 4),
        }
        for q, score_val in ranked
    ]


def evaluate_predictions(y_true: np.ndarray, probs: np.ndarray) -> dict[str, Any]:
    y_pred = probs.argmax(axis=1)
    recalls = recall_score(y_true, y_pred, labels=[0, 1, 2], average=None, zero_division=0)
    return {
        "accuracy": round(float(accuracy_score(y_true, y_pred)), 4),
        "macro_f1": round(float(f1_score(y_true, y_pred, average="macro", zero_division=0)), 4),
        "per_class_recall": {DOSHA_CLASSES[i]: round(float(recalls[i]), 4) for i in range(3)},
        "confusion_matrix": confusion_matrix(y_true, y_pred, labels=[0, 1, 2]).tolist(),
        "ece": compute_ece(probs, y_true),
    }


def run_training(
    csv_path: Path,
    form_path: Path,
    output_dir: Path,
    model_name: str = "prakriti_ann",
    model_version: str = "v1.0.0-nimhans",
    min_rows: int = 300,
    min_per_class: int = 50,
    seed: int = 42,
    epochs: int = 60,
    dual_type_margin: float = 0.10,
    confidence_threshold: float = 0.50,
    baseline_margin: float = 0.01,
    allow_exception: bool = False,
) -> dict[str, Any]:
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(seed)

    artifact_dir = output_dir / model_version
    artifact_dir.mkdir(parents=True, exist_ok=True)
    sealed_log_path = artifact_dir / "sealed_test_access.json"
    if sealed_log_path.exists():
        raise RuntimeError(
            f"Sealed test set already accessed for {model_version} at {sealed_log_path}. "
            "Second evaluation on the sealed test set is forbidden (Phase 5 §5.4)."
        )

    form_schema = json.loads(form_path.read_text(encoding="utf-8"))
    expected_form_version = form_schema["form_version"]
    fields = form_schema["fields"]
    question_codes = [f["code"] for f in fields]
    question_labels = {f["code"]: f.get("labels", {}).get("en", f["code"]) for f in fields}
    option_vocab = {f["code"]: [o["code"] for o in f["options"]] for f in fields}

    df_raw = pd.read_csv(csv_path)
    missing_cols = [c for c in ["record_id", "form_version", "label_primary", "consent_basis", "label_source"] + question_codes if c not in df_raw.columns]
    if missing_cols:
        raise ValueError(f"CSV schema mismatch against {form_path.name}: missing columns {missing_cols}")

    # Filter consent & label_source
    df = df_raw.drop_duplicates(subset=["record_id"]).copy()
    consent_ok = df["consent_basis"].fillna("").astype(str).str.strip().ne("") & ~df["consent_basis"].astype(str).str.upper().isin(["NO_CONSENT", "DECLINED"])
    df = df[consent_ok].copy()

    if not allow_exception:
        df = df[df["label_source"].astype(str).str.upper() == "DOCTOR_INDEPENDENT"].copy()

    df["label_primary"] = df["label_primary"].astype(str).str.strip().str.upper()
    df = df[df["label_primary"].isin(DOSHA_CLASSES)].copy()
    df = df[df["form_version"].astype(str).str.strip() == expected_form_version].copy()

    quality_report = build_quality_report(df_raw, df, question_codes, expected_form_version)
    print("=== Data Quality Report ===")
    print(json.dumps(quality_report, indent=2))

    # Enforce minimum record & class floors
    if len(df) < min_rows:
        raise ValueError(f"Training Refused: {len(df)} valid rows < minimum floor {min_rows}.")
    for cls_name in DOSHA_CLASSES:
        cnt = int((df["label_primary"] == cls_name).sum())
        if cnt < min_per_class:
            raise ValueError(f"Training Refused: class '{cls_name}' has {cnt} rows < minimum {min_per_class}.")

    X, slices = encode_dataframe(df, question_codes, option_vocab)
    label_to_idx = {c: i for i, c in enumerate(DOSHA_CLASSES)}
    y = df["label_primary"].map(label_to_idx).to_numpy(dtype=np.int64)
    record_ids = df["record_id"].astype(str).to_numpy()

    # Patient-level stratified split: 70% train, 15% val, 15% sealed test
    idx_all = np.arange(len(df))
    idx_train, idx_temp, y_train, y_temp = train_test_split(idx_all, y, test_size=0.30, stratify=y, random_state=seed)
    idx_val, idx_test, y_val, y_test = train_test_split(idx_temp, y_temp, test_size=0.50, stratify=y_temp, random_state=seed)

    assert set(record_ids[idx_train]).isdisjoint(set(record_ids[idx_val]))
    assert set(record_ids[idx_train]).isdisjoint(set(record_ids[idx_test]))
    assert set(record_ids[idx_val]).isdisjoint(set(record_ids[idx_test]))

    X_train, X_val, X_test = X[idx_train], X[idx_val], X[idx_test]

    # Baseline 1: Majority Class
    maj_cls = int(Counter(y_train).most_common(1)[0][0])
    maj_probs_test = np.zeros((len(y_test), 3), dtype=np.float32)
    maj_probs_test[:, maj_cls] = 1.0
    majority_metrics = evaluate_predictions(y_test, maj_probs_test)

    # Baseline 2: Logistic Regression (tuned on train CV only)
    best_c = 1.0
    best_cv_f1 = -1.0
    skf = StratifiedKFold(n_splits=5, shuffle=True, random_state=seed)
    for c_val in [0.1, 1.0, 10.0]:
        cv_f1s = []
        for tr_i, va_i in skf.split(X_train, y_train):
            lr_cv = LogisticRegression(C=c_val, max_iter=1000, random_state=seed)
            lr_cv.fit(X_train[tr_i], y_train[tr_i])
            cv_f1s.append(f1_score(y_train[va_i], lr_cv.predict(X_train[va_i]), average="macro", zero_division=0))
        if float(np.mean(cv_f1s)) > best_cv_f1:
            best_cv_f1 = float(np.mean(cv_f1s))
            best_c = c_val

    lr = LogisticRegression(C=best_c, max_iter=1000, random_state=seed)
    lr.fit(X_train, y_train)
    logreg_metrics = evaluate_predictions(y_test, lr.predict_proba(X_test))

    # Prakriti ANN (2 hidden layers + Dropout)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    model = PrakritiMLP(input_dim=X.shape[1], hidden1=128, hidden2=64, dropout=0.25, num_classes=3).to(device)
    optimizer = torch.optim.AdamW(model.parameters(), lr=1e-3, weight_decay=1e-4)
    criterion = nn.CrossEntropyLoss()

    train_loader = DataLoader(TensorDataset(torch.tensor(X_train), torch.tensor(y_train)), batch_size=32, shuffle=True)
    best_val_loss = float("inf")
    best_state = None
    for _ in range(epochs):
        model.train()
        for bx, by in train_loader:
            bx, by = bx.to(device), by.to(device)
            optimizer.zero_grad()
            loss = criterion(model(bx), by)
            loss.backward()
            optimizer.step()

        model.eval()
        with torch.no_grad():
            val_logits_t = model(torch.tensor(X_val, device=device))
            val_loss = float(criterion(val_logits_t, torch.tensor(y_val, device=device)).item())
        if val_loss < best_val_loss:
            best_val_loss = val_loss
            best_state = {k: v.cpu().clone() for k, v in model.state_dict().items()}

    if best_state is not None:
        model.load_state_dict(best_state)
    model.to(device)
    model.eval()

    with torch.no_grad():
        val_logits = model(torch.tensor(X_val, device=device)).cpu().numpy()
        temperature = fit_temperature(val_logits, y_val)
        test_logits = model(torch.tensor(X_test, device=device)).cpu().numpy()
        test_probs = torch.softmax(torch.tensor(test_logits) / temperature, dim=1).numpy()

    ann_metrics = evaluate_predictions(y_test, test_probs)
    best_baseline_f1 = max(majority_metrics["macro_f1"], logreg_metrics["macro_f1"])
    best_baseline_name = (
        "logistic_regression"
        if logreg_metrics["macro_f1"] >= majority_metrics["macro_f1"]
        else "majority_class"
    )
    best_baseline_ece = (
        logreg_metrics["ece"]
        if best_baseline_name == "logistic_regression"
        else majority_metrics["ece"]
    )
    f1_delta = round(ann_metrics["macro_f1"] - best_baseline_f1, 4)
    ece_improvement = round(best_baseline_ece - ann_metrics["ece"], 4)
    beats_baseline = bool(ann_metrics["macro_f1"] > (best_baseline_f1 + baseline_margin))

    # Subgroup metrics (e.g. who_answered / language if >1 subgroup with >=10 test rows)
    subgroups: dict[str, Any] = {}
    df_test = df.iloc[idx_test].reset_index(drop=True)
    for col in ["who_answered", "language"]:
        if col in df_test.columns:
            col_metrics = {}
            for val, grp in df_test.groupby(col):
                if len(grp) >= 5:
                    g_idx = grp.index.to_numpy()
                    col_metrics[str(val)] = {
                        "count": int(len(grp)),
                        "accuracy": round(float(accuracy_score(y_test[g_idx], test_probs[g_idx].argmax(axis=1))), 4),
                    }
            if col_metrics:
                subgroups[col] = col_metrics

    # Export 20 sample attribution explanations for clinician review
    sample_explanations = []
    for i in range(min(20, len(X_test))):
        probs_i = test_probs[i]
        order = np.argsort(-probs_i)
        p1, p2 = float(probs_i[order[0]]), float(probs_i[order[1]])
        is_dual = (p1 - p2) <= dual_type_margin
        abstain = p1 < confidence_threshold
        top3 = compute_attributions(model, X_test[i], int(order[0]), slices, question_labels, device)
        sample_explanations.append(
            {
                "sample_index": i,
                "actual_dosha": DOSHA_CLASSES[int(y_test[i])],
                "predicted_dosha": None if abstain else DOSHA_CLASSES[int(order[0])],
                "dual_type": is_dual,
                "secondary_dosha": DOSHA_CLASSES[int(order[1])] if is_dual else None,
                "abstention_message": LOW_CONFIDENCE_MSG if abstain else None,
                "probabilities": {DOSHA_CLASSES[j]: round(float(probs_i[j]), 4) for j in range(3)},
                "top_3_questions": top3,
            }
        )

    # Save artifacts
    model_pt_path = artifact_dir / "model.pt"
    torch.save(
        {
            "state_dict": {k: v.cpu() for k, v in model.state_dict().items()},
            "input_dim": int(X.shape[1]),
            "hidden1": 128,
            "hidden2": 64,
            "dropout": 0.25,
            "num_classes": 3,
            "classes": DOSHA_CLASSES,
            "temperature": temperature,
            "dual_type_margin": dual_type_margin,
            "confidence_threshold": confidence_threshold,
            "model_name": model_name,
            "model_version": model_version,
        },
        model_pt_path,
    )

    encoder_path = artifact_dir / "encoder.json"
    encoder_path.write_text(
        json.dumps(
            {
                "form_version": expected_form_version,
                "question_codes": question_codes,
                "question_labels": question_labels,
                "option_vocab": option_vocab,
                "classes": DOSHA_CLASSES,
                "allow_list": question_codes + ["form_version"],
            },
            indent=2,
        ),
        encoding="utf-8",
    )

    quality_path = artifact_dir / "quality_report.json"
    quality_path.write_text(json.dumps(quality_report, indent=2), encoding="utf-8")

    device_name = torch.cuda.get_device_name(0) if device.type == "cuda" else (platform.processor() or "cpu")
    cuda_version = torch.version.cuda if device.type == "cuda" else None

    evaluation_report = {
        "model_name": model_name,
        "model_version": model_version,
        "device_used": str(device),
        "device_name": device_name,
        "cuda_version": cuda_version,
        "seed": seed,
        "splits": {"train": int(len(X_train)), "val": int(len(X_val)), "sealed_test": int(len(X_test))},
        "temperature": temperature,
        "baselines": {"majority_class": majority_metrics, "logistic_regression": logreg_metrics},
        "ann_calibrated": ann_metrics,
        "baseline_margin": baseline_margin,
        "f1_delta_vs_best_baseline": f1_delta,
        "ece_improvement_vs_best_baseline": ece_improvement,
        "beats_best_baseline": beats_baseline,
        "subgroup_metrics": subgroups,
        "sample_attributions": sample_explanations,
    }
    eval_path = artifact_dir / "evaluation_report.json"
    eval_path.write_text(json.dumps(evaluation_report, indent=2), encoding="utf-8")

    sealed_log_path.write_text(
        json.dumps(
            {
                "model_name": model_name,
                "model_version": model_version,
                "accessed_at": datetime.now(timezone.utc).isoformat(),
                "reason": "Single-use sealed test evaluation",
                "metrics": ann_metrics,
            },
            indent=2,
        ),
        encoding="utf-8",
    )

    try:
        git_commit = subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], stderr=subprocess.DEVNULL).decode().strip()
    except Exception:
        git_commit = "unknown"

    csv_hash = sha256_file(csv_path)
    form_hash = sha256_file(form_path)
    model_hash = sha256_file(model_pt_path)
    encoder_hash = sha256_file(encoder_path)

    model_card = {
        "model_name": model_name,
        "model_version": model_version,
        "approval_status": "PENDING_CLINICAL_APPROVAL",
        "intended_use": "Advisory Prakriti suggestion from structured questionnaire; clinician retains final authority.",
        "form_version": expected_form_version,
        "dataset_sha256": csv_hash,
        "seed": seed,
        "git_commit": git_commit,
        "device_used": str(device),
        "device_name": device_name,
        "cuda_version": cuda_version,
        "library_versions": {
            "python": platform.python_version(),
            "torch": torch.__version__,
            "numpy": np.__version__,
            "pandas": pd.__version__,
        },
        "metrics_summary": {
            "ann": ann_metrics,
            "logistic_regression": logreg_metrics,
            "majority_class": majority_metrics,
            "baseline_margin": baseline_margin,
            "f1_delta_vs_best_baseline": f1_delta,
            "ece_improvement_vs_best_baseline": ece_improvement,
            "beats_best_baseline": beats_baseline,
        },
        "known_limitations": [
            "Trained on NIMHANS/CSIR published cohorts; prospective hospital shadow evaluation required before clinical approval.",
            "Abstains below confidence threshold; dual-type flagged within 10-point probability margin.",
        ],
    }
    (artifact_dir / "model_card.json").write_text(json.dumps(model_card, indent=2), encoding="utf-8")

    manifest = {
        "model_name": model_name,
        "model_version": model_version,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "files": {
            "input_csv": {"path": csv_path.name, "sha256": csv_hash},
            "form_schema": {"path": form_path.name, "sha256": form_hash},
            "model_pt": {"path": "model.pt", "sha256": model_hash},
            "encoder_json": {"path": "encoder.json", "sha256": encoder_hash},
        },
    }
    (artifact_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return evaluation_report


def main() -> int:
    parser = argparse.ArgumentParser(description="Train AyurSutra Model 1 (Prakriti ANN)")
    parser.add_argument("--csv", required=True, type=Path, help="Path to zero-PII Prakriti CSV")
    parser.add_argument("--form", required=True, type=Path, help="Path to matching form_*.json schema")
    parser.add_argument("--output-dir", default=Path("artifacts"), type=Path)
    parser.add_argument("--model-name", default="prakriti_ann")
    parser.add_argument("--model-version", default="v1.0.0-nimhans")
    parser.add_argument("--min-rows", type=int, default=300)
    parser.add_argument("--min-per-class", type=int, default=50)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--epochs", type=int, default=60)
    parser.add_argument("--dual-type-margin", type=float, default=0.10)
    parser.add_argument("--confidence-threshold", type=float, default=0.50)
    parser.add_argument("--baseline-margin", type=float, default=0.01)
    parser.add_argument("--allow-exception", action="store_true")
    args = parser.parse_args()

    try:
        report = run_training(
            csv_path=args.csv,
            form_path=args.form,
            output_dir=args.output_dir,
            model_name=args.model_name,
            model_version=args.model_version,
            min_rows=args.min_rows,
            min_per_class=args.min_per_class,
            seed=args.seed,
            epochs=args.epochs,
            dual_type_margin=args.dual_type_margin,
            confidence_threshold=args.confidence_threshold,
            baseline_margin=args.baseline_margin,
            allow_exception=args.allow_exception,
        )
        print("=== Training Complete ===")
        print(f"Majority: {report['baselines']['majority_class']}")
        print(f"LogReg:   {report['baselines']['logistic_regression']}")
        print(
            f"ANN:      {report['ann_calibrated']} "
            f"(beats_baseline={report['beats_best_baseline']}, "
            f"f1_delta={report['f1_delta_vs_best_baseline']}, "
            f"ece_improvement={report['ece_improvement_vs_best_baseline']})"
        )
        return 0
    except Exception as exc:
        print(f"TRAINING REFUSED / ERROR: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
