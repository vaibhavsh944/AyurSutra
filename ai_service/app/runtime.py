"""Offline Model 1 (Prakriti ANN) Runtime & SHA-256 Integrity Manager for ai_service."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import numpy as np
import torch
import torch.nn as nn

DOSHA_CLASSES = ["VATA", "PITTA", "KAPHA"]
LOW_CONFIDENCE_MSG = "Not enough confidence — use clinical assessment"
FORBIDDEN_PII_KEYS = frozenset({
    "name", "patient_name", "first_name", "last_name", "uhid",
    "phone", "phone_number", "mobile", "address", "street",
    "pincode", "email", "aadhar", "aadhaar", "national_id", "dob", "date_of_birth",
})


class PrakritiMLP(nn.Module):
    """Mirror of college_gpu_bundle PrakritiMLP for offline inference."""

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


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


class LoadedModelBundle:
    def __init__(
        self,
        model: PrakritiMLP,
        encoder: dict[str, Any],
        meta: dict[str, Any],
        sha256_hash: str,
        artifact_dir: Path,
    ):
        self.model = model
        self.encoder = encoder
        self.meta = meta
        self.sha256_hash = sha256_hash
        self.artifact_dir = artifact_dir
        self.allow_list = set(encoder["allow_list"])
        self.question_codes: list[str] = encoder["question_codes"]
        self.question_labels: dict[str, str] = encoder.get("question_labels", {})
        self.option_vocab: dict[str, list[str]] = encoder["option_vocab"]
        self.temperature: float = float(meta.get("temperature", 1.0))
        self.dual_type_margin: float = float(meta.get("dual_type_margin", 0.10))
        self.confidence_threshold: float = float(meta.get("confidence_threshold", 0.50))
        self.status: str = "SHADOW"

    def encode_inputs(self, inputs: dict[str, Any]) -> tuple[np.ndarray, list[tuple[str, str]]]:
        for k in inputs.keys():
            if k.strip().lower() in FORBIDDEN_PII_KEYS:
                raise ValueError(f"Zero-identifier violation: forbidden key '{k}'")
            if k not in self.allow_list:
                raise ValueError(f"Allow-list violation: unknown field '{k}'")

        vec: list[float] = []
        slices: list[tuple[str, str]] = []
        for q in self.question_codes:
            ans = str(inputs.get(q, "") or "").strip().upper()
            for opt in self.option_vocab[q]:
                vec.append(1.0 if ans == opt.upper() else 0.0)
                slices.append((q, opt))
        return np.array(vec, dtype=np.float32), slices

    def predict(self, inputs: dict[str, Any]) -> dict[str, Any]:
        x_row, slices = self.encode_inputs(inputs)
        self.model.eval()
        x_t = torch.tensor(x_row[None, :], dtype=torch.float32, requires_grad=True)
        logits = self.model(x_t)
        probs_t = torch.softmax(logits / self.temperature, dim=1)
        probs = probs_t[0].detach().numpy()

        order = np.argsort(-probs)
        top_idx = int(order[0])
        second_idx = int(order[1])
        p1, p2 = float(probs[top_idx]), float(probs[second_idx])

        # Gradient x Input attribution
        self.model.zero_grad()
        logits[0, top_idx].backward()
        grad_x_inp = (x_t.grad[0] * x_t[0]).detach().numpy()

        q_scores: dict[str, float] = {}
        q_answers: dict[str, str] = {}
        for idx, (q_code, opt_code) in enumerate(slices):
            q_scores[q_code] = q_scores.get(q_code, 0.0) + float(grad_x_inp[idx])
            if x_row[idx] > 0.5:
                q_answers[q_code] = opt_code

        total_questions = max(1, len(self.question_codes))
        answered_count = len(q_answers)
        min_required = min(total_questions, max(1, round(total_questions * 0.70)))
        insufficient_answers = answered_count < min_required

        top_3 = [
            {
                "question_code": q,
                "question_label": self.question_labels.get(q, q),
                "answer": q_answers[q],
                "contribution": round(val, 4),
            }
            for q, val in sorted(
                ((q_code, s) for q_code, s in q_scores.items() if q_code in q_answers),
                key=lambda kv: abs(kv[1]),
                reverse=True,
            )[:3]
        ]

        is_dual = (p1 - p2) <= self.dual_type_margin
        # Guard against low-confidence noise and balanced 3-way ties (~1/3 each)
        effective_min_conf = max(self.confidence_threshold, 0.42)
        three_way_balanced = (p1 < 0.45) and ((p1 + p2) < 0.78)
        abstain = insufficient_answers or (p1 < effective_min_conf) or three_way_balanced

        return {
            "status": "OK",
            "advisory": True,
            "answered_count": answered_count,
            "total_questions": total_questions,
            "min_required_questions": min_required,
            "insufficient_answers": insufficient_answers,
            "abstained": bool(abstain),
            "model_name": self.meta.get("model_name", "prakriti_ann"),
            "model_version": self.meta.get("model_version", "unknown"),
            "leading_dosha": None if abstain else DOSHA_CLASSES[top_idx],
            "dual_type": is_dual and not abstain,
            "secondary_dosha": DOSHA_CLASSES[second_idx] if (is_dual and not abstain) else None,
            "confidence": round(p1, 4),
            "abstention_message": LOW_CONFIDENCE_MSG if abstain else None,
            "probabilities": {DOSHA_CLASSES[i]: round(float(probs[i]), 4) for i in range(3)},
            "top_3_questions": top_3,
        }


class ModelRuntimeManager:
    def __init__(self) -> None:
        self.bundles: dict[str, LoadedModelBundle] = {}
        self.disabled_reasons: dict[str, str] = {}

    def load_bundle(self, artifact_dir: Path, expected_sha256: str | None = None, model_name: str = "prakriti_ann") -> LoadedModelBundle:
        model_pt = artifact_dir / "model.pt"
        encoder_json = artifact_dir / "encoder.json"
        if not model_pt.exists() or not encoder_json.exists():
            raise FileNotFoundError(f"Missing model.pt or encoder.json in {artifact_dir}")

        actual_hash = sha256_file(model_pt)
        if expected_sha256 and actual_hash.lower() != expected_sha256.lower():
            reason = f"SHA-256 tamper mismatch for {model_name}: expected {expected_sha256}, got {actual_hash}"
            self.bundles.pop(model_name, None)
            self.disabled_reasons[model_name] = reason
            raise ValueError(reason)

        ckpt = torch.load(model_pt, map_location="cpu", weights_only=True)
        encoder = json.loads(encoder_json.read_text(encoding="utf-8"))
        model = PrakritiMLP(
            input_dim=int(ckpt["input_dim"]),
            hidden1=int(ckpt.get("hidden1", 128)),
            hidden2=int(ckpt.get("hidden2", 64)),
            dropout=float(ckpt.get("dropout", 0.25)),
            num_classes=int(ckpt.get("num_classes", 3)),
        )
        model.load_state_dict(ckpt["state_dict"])
        model.eval()

        bundle = LoadedModelBundle(model=model, encoder=encoder, meta=ckpt, sha256_hash=actual_hash, artifact_dir=artifact_dir)
        self.bundles[model_name] = bundle
        self.disabled_reasons.pop(model_name, None)
        return bundle

    def disable_model(self, model_name: str, reason: str = "MODEL_DISABLED") -> None:
        self.bundles.pop(model_name, None)
        self.disabled_reasons[model_name] = reason


runtime_manager = ModelRuntimeManager()
