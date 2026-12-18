"""From-Scratch GPU Training Pipeline for AyurSutra Neural RAG Suite (Zero Pre-Trained Models).

Trains all 4 PyTorch models from random initialization (seed=42) on local GPU (RTX 3050)
using strictly verified CCRAS, Patient FAQ, and Live Website/Hospital datasets:
  1. AyurSubwordTokenizer     -> domain subword vocabulary (tokenizer.json)
  2. AyurBiEncoder1024        -> contrastive InfoNCE Transformer retriever (bi_encoder.pt)
  3. AyurIntentRouterNet      -> calibrated BiGRU+CNN 9-class intent router (intent_router.pt)
  4. AyurSentenceCrossEncoder -> pair Transformer relevance + role ranker (cross_encoder.pt)
  5. AyurPointerGeneratorLLM  -> pointer-generator copy Transformer summarizer (pointer_gen.pt)

Saves immutable SHA-256 verified artifact bundle in:
  ai_service/artifacts/rag_from_scratch_v1/
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
import re
import sys
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, confusion_matrix, f1_score, roc_auc_score
from torch.utils.data import DataLoader, Dataset

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from ai_service.app.rag_models import (
    BOS_ID,
    EOS_ID,
    INTENT_LABELS,
    PAD_ID,
    AyurBiEncoder1024,
    AyurIntentRouterNet,
    AyurPointerGeneratorLLM,
    AyurSentenceCrossEncoder,
    AyurSubwordTokenizer,
)

DATASET_DIR = REPO_ROOT / "ai_service" / "artifacts" / "rag_dataset_v1"
OUT_DIR = REPO_ROOT / "ai_service" / "artifacts" / "rag_from_scratch_v1"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def set_seed(seed: int = 42) -> None:
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(seed)


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            s = line.strip()
            if s:
                rows.append(json.loads(s))
    return rows


def pad_sequences(seqs: list[list[int]], max_len: int | None = None) -> torch.Tensor:
    target_len = max_len or max(len(s) for s in seqs)
    out = torch.full((len(seqs), target_len), PAD_ID, dtype=torch.long)
    for i, s in enumerate(seqs):
        trunc = s[:target_len]
        out[i, : len(trunc)] = torch.tensor(trunc, dtype=torch.long)
    return out


# ---------------------------------------------------------------------------
# PyTorch Datasets
# ---------------------------------------------------------------------------

class RetrievalTripletDataset(Dataset):
    def __init__(self, rows: list[dict[str, Any]], tok: AyurSubwordTokenizer, max_len: int = 160):
        self.items = [
            (
                tok.encode(r["query"], max_len=64, add_cls=True, add_eos=True),
                tok.encode(r["pos_text"], max_len=max_len, add_cls=True, add_eos=True),
                tok.encode(r["neg_text"], max_len=max_len, add_cls=True, add_eos=True),
            )
            for r in rows
        ]

    def __len__(self) -> int:
        return len(self.items)

    def __getitem__(self, idx: int) -> tuple[list[int], list[int], list[int]]:
        return self.items[idx]


class IntentDataset(Dataset):
    def __init__(self, rows: list[dict[str, Any]], tok: AyurSubwordTokenizer, max_len: int = 64):
        lbl_map = {name: i for i, name in enumerate(INTENT_LABELS)}
        self.items = [
            (tok.encode(r["query"], max_len=max_len, add_cls=True, add_eos=True), lbl_map[r["intent"]])
            for r in rows
            if r["intent"] in lbl_map
        ]

    def __len__(self) -> int:
        return len(self.items)

    def __getitem__(self, idx: int) -> tuple[list[int], int]:
        return self.items[idx]


class SentencePairDataset(Dataset):
    def __init__(self, rows: list[dict[str, Any]], tok: AyurSubwordTokenizer, max_len: int = 128):
        self.items = []
        for r in rows:
            i_ids, s_ids = tok.encode_pair(r["query"], r["sentence"], max_len=max_len)
            self.items.append((i_ids, s_ids, float(r["label"]), int(r.get("role", 0))))

    def __len__(self) -> int:
        return len(self.items)

    def __getitem__(self, idx: int) -> tuple[list[int], list[int], float, int]:
        return self.items[idx]


class PointerGenDataset(Dataset):
    def __init__(self, rows: list[dict[str, Any]], tok: AyurSubwordTokenizer, max_src: int = 240, max_tgt: int = 112):
        self.items = []
        for r in rows:
            src_ids = tok.encode(f"{r['query']} [SEP] {r['context']}", max_len=max_src, add_cls=True, add_eos=True)
            t_raw = tok.encode(r["target"], max_len=max_tgt - 2)
            tgt_in = [BOS_ID] + t_raw
            tgt_out = t_raw + [EOS_ID]
            self.items.append((src_ids, tgt_in, tgt_out))

    def __len__(self) -> int:
        return len(self.items)

    def __getitem__(self, idx: int) -> tuple[list[int], list[int], list[int]]:
        return self.items[idx]


# ---------------------------------------------------------------------------
# Baseline Comparisons (TF-IDF & Logistic Regression)
# ---------------------------------------------------------------------------

def evaluate_retrieval_vs_tfidf(
    corpus_chunks: list[dict[str, Any]],
    val_rows: list[dict[str, Any]],
    bi_encoder: AyurBiEncoder1024,
    tok: AyurSubwordTokenizer,
    device: torch.device,
) -> dict[str, Any]:
    """Compare TF-IDF baseline vs trained AyurBiEncoder1024 over full real chunk pool."""
    # Evaluate over unique chunk texts cleanly
    corpus_texts = [c["content"][:1600] for c in corpus_chunks]
    corpus_ids = [c["chunk_id"] for c in corpus_chunks]

    vec = TfidfVectorizer(ngram_range=(1, 2), max_features=12000)
    tfidf_corpus = vec.fit_transform(corpus_texts)

    # Encode all chunks via trained BiEncoder
    bi_encoder.eval()
    chunk_vecs_list: list[np.ndarray] = []
    with torch.no_grad():
        for i in range(0, len(corpus_texts), 64):
            batch_seqs = [tok.encode(t, max_len=bi_encoder.max_len, add_cls=True, add_eos=True) for t in corpus_texts[i : i + 64]]
            t_in = pad_sequences(batch_seqs).to(device)
            v = bi_encoder(t_in).cpu().numpy()
            chunk_vecs_list.append(v)
    nn_corpus = np.vstack(chunk_vecs_list)  # [N, 1024]

    eval_sample = val_rows[: min(300, len(val_rows))]
    queries = [r["query"] for r in eval_sample]
    targets = [r["chunk_id"] for r in eval_sample]

    tfidf_q = vec.transform(queries)
    tfidf_sims = (tfidf_q @ tfidf_corpus.T).toarray()

    q_vecs_list: list[np.ndarray] = []
    with torch.no_grad():
        for i in range(0, len(queries), 64):
            q_seqs = [tok.encode(q, max_len=bi_encoder.max_len, add_cls=True, add_eos=True) for q in queries[i : i + 64]]
            t_q = pad_sequences(q_seqs).to(device)
            q_vecs_list.append(bi_encoder(t_q).cpu().numpy())
    nn_q = np.vstack(q_vecs_list)
    nn_sims = nn_q @ nn_corpus.T

    def _calc_metrics(sim_mat: np.ndarray) -> dict[str, float]:
        r1 = r3 = r5 = 0
        mrr = 0.0
        for row_i, tgt_id in enumerate(targets):
            ranked = np.argsort(-sim_mat[row_i])
            ranked_ids = [corpus_ids[idx] for idx in ranked[:10]]
            if tgt_id in ranked_ids:
                pos = ranked_ids.index(tgt_id) + 1
                if pos == 1:
                    r1 += 1
                if pos <= 3:
                    r3 += 1
                if pos <= 5:
                    r5 += 1
                mrr += 1.0 / pos
        n = max(1, len(targets))
        return {
            "recall_at_1": round(r1 / n, 4),
            "recall_at_3": round(r3 / n, 4),
            "recall_at_5": round(r5 / n, 4),
            "mrr_at_10": round(mrr / n, 4),
        }

    return {
        "eval_queries": len(eval_sample),
        "corpus_size": len(corpus_chunks),
        "tfidf_baseline": _calc_metrics(tfidf_sims),
        "bi_encoder_1024": _calc_metrics(nn_sims),
    }


def fit_temperature_softmax(logits: np.ndarray, labels: np.ndarray) -> float:
    logits_t = torch.tensor(logits, dtype=torch.float32)
    labels_t = torch.tensor(labels, dtype=torch.long)
    best_t, best_nll = 1.0, float("inf")
    crit = nn.CrossEntropyLoss()
    for t in np.linspace(0.4, 2.5, 85):
        with torch.no_grad():
            nll = float(crit(logits_t / float(t), labels_t).item())
        if nll < best_nll:
            best_nll = nll
            best_t = float(t)
    return round(best_t, 4)


def compute_ece(probs: np.ndarray, labels: np.ndarray, n_bins: int = 10) -> float:
    conf = probs.max(axis=1)
    preds = probs.argmax(axis=1)
    acc = (preds == labels).astype(float)
    bins = np.linspace(0.0, 1.0, n_bins + 1)
    ece = 0.0
    n = max(1, len(labels))
    for i in range(n_bins):
        m = (conf > bins[i]) & (conf <= bins[i + 1]) if i > 0 else (conf >= bins[i]) & (conf <= bins[i + 1])
        if np.any(m):
            ece += (np.sum(m) / n) * abs(float(np.mean(acc[m])) - float(np.mean(conf[m])))
    return round(float(ece), 4)


# ---------------------------------------------------------------------------
# Training Loops
# ---------------------------------------------------------------------------

def train_all(device_str: str = "auto", seed: int = 42) -> dict[str, Any]:
    set_seed(seed)
    t_total_0 = time.perf_counter()
    if device_str == "auto":
        device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    else:
        device = torch.device(device_str)
    print(f"[RAG TRAIN] Device: {device} | Seed: {seed}")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    corpus_chunks = load_jsonl(DATASET_DIR / "corpus_chunks.jsonl")
    ret_tr = load_jsonl(DATASET_DIR / "retrieval_train.jsonl")
    ret_va = load_jsonl(DATASET_DIR / "retrieval_val.jsonl")
    int_tr = load_jsonl(DATASET_DIR / "intent_train.jsonl")
    int_va = load_jsonl(DATASET_DIR / "intent_val.jsonl")
    sen_tr = load_jsonl(DATASET_DIR / "sentence_train.jsonl")
    sen_va = load_jsonl(DATASET_DIR / "sentence_val.jsonl")
    hum_tr = load_jsonl(DATASET_DIR / "humanizer_train.jsonl")
    hum_va = load_jsonl(DATASET_DIR / "humanizer_val.jsonl")

    # Step 1: Build Subword Tokenizer strictly from corpus & train split
    vocab_texts = (
        [c["content"] for c in corpus_chunks]
        + [r["query"] for r in ret_tr]
        + [r["query"] for r in int_tr]
        + [r["target"] for r in hum_tr]
    )
    tokenizer = AyurSubwordTokenizer.train_from_texts(vocab_texts, max_vocab_size=8000, min_freq=2)
    tokenizer.save(OUT_DIR / "tokenizer.json")
    print(f"[1/4] AyurSubwordTokenizer built: vocab_size={tokenizer.vocab_size}")

    history: dict[str, Any] = {}

    # ------------------------------------------------------------------
    # Step 2: Contrastive Bi-Encoder Retriever (InfoNCE -> 1024-dim)
    # ------------------------------------------------------------------
    print("\n[2/4] Training AyurBiEncoder1024 (Contrastive InfoNCE Loss)...")
    bi_cfg = {
        "vocab_size": tokenizer.vocab_size,
        "d_model": 192,
        "nhead": 4,
        "num_layers": 2,
        "dim_ff": 384,
        "embed_dim": 1024,
        "max_len": 192,
        "dropout": 0.1,
    }
    bi_model = AyurBiEncoder1024(**bi_cfg).to(device)
    bi_tr_ds = RetrievalTripletDataset(ret_tr, tokenizer, max_len=160)
    bi_va_ds = RetrievalTripletDataset(ret_va, tokenizer, max_len=160)

    def _ret_collate(batch):
        qs, ps, ns = zip(*batch)
        return pad_sequences(list(qs)), pad_sequences(list(ps)), pad_sequences(list(ns))

    bi_tr_dl = DataLoader(bi_tr_ds, batch_size=32, shuffle=True, collate_fn=_ret_collate)
    bi_va_dl = DataLoader(bi_va_ds, batch_size=32, shuffle=False, collate_fn=_ret_collate)
    opt_bi = torch.optim.AdamW(bi_model.parameters(), lr=3.5e-4, weight_decay=1e-2)
    bi_epochs = 12
    sched_bi = torch.optim.lr_scheduler.CosineAnnealingLR(opt_bi, T_max=bi_epochs)

    bi_hist = {"train_loss": [], "val_loss": []}
    best_bi_val = float("inf")
    best_bi_state = None
    temp = 0.06
    for ep in range(1, bi_epochs + 1):
        bi_model.train()
        tr_loss = 0.0
        for q_t, p_t, n_t in bi_tr_dl:
            q_t, p_t, n_t = q_t.to(device), p_t.to(device), n_t.to(device)
            opt_bi.zero_grad()
            qv = bi_model(q_t)
            pv = bi_model(p_t)
            nv = bi_model(n_t)
            # In-batch positives + explicit hard negatives
            candidates = torch.cat([pv, nv], dim=0)  # [2B, 1024]
            logits = (qv @ candidates.T) / temp  # [B, 2B]
            labels = torch.arange(qv.size(0), device=device)
            loss = F.cross_entropy(logits, labels)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(bi_model.parameters(), 1.0)
            opt_bi.step()
            tr_loss += float(loss.item()) * qv.size(0)
        sched_bi.step()
        tr_loss /= max(1, len(bi_tr_ds))

        bi_model.eval()
        va_loss = 0.0
        with torch.no_grad():
            for q_t, p_t, n_t in bi_va_dl:
                q_t, p_t, n_t = q_t.to(device), p_t.to(device), n_t.to(device)
                qv, pv, nv = bi_model(q_t), bi_model(p_t), bi_model(n_t)
                candidates = torch.cat([pv, nv], dim=0)
                logits = (qv @ candidates.T) / temp
                labels = torch.arange(qv.size(0), device=device)
                va_loss += float(F.cross_entropy(logits, labels).item()) * qv.size(0)
        va_loss /= max(1, len(bi_va_ds))
        bi_hist["train_loss"].append(round(tr_loss, 4))
        bi_hist["val_loss"].append(round(va_loss, 4))
        if va_loss < best_bi_val:
            best_bi_val = va_loss
            best_bi_state = {k: v.cpu().clone() for k, v in bi_model.state_dict().items()}
        print(f"  Epoch {ep:02d}/{bi_epochs} | train_loss={tr_loss:.4f} | val_loss={va_loss:.4f}")

    if best_bi_state:
        bi_model.load_state_dict({k: v.to(device) for k, v in best_bi_state.items()})
    ret_eval = evaluate_retrieval_vs_tfidf(corpus_chunks, ret_va, bi_model, tokenizer, device)
    print(f"  Retrieval Eval vs TF-IDF: {ret_eval}")
    torch.save({"config": bi_cfg, "state_dict": best_bi_state or bi_model.cpu().state_dict()}, OUT_DIR / "bi_encoder.pt")
    history["bi_encoder"] = bi_hist

    # ------------------------------------------------------------------
    # Step 3: Intent Router Classifier (BiGRU + Conv1D + Temperature)
    # ------------------------------------------------------------------
    print("\n[3/4] Training AyurIntentRouterNet (9 Hospital & Safety Intents)...")
    int_cfg = {"vocab_size": tokenizer.vocab_size, "num_classes": len(INTENT_LABELS), "d_emb": 128, "dropout": 0.30}
    int_model = AyurIntentRouterNet(**int_cfg).to(device)
    int_tr_ds = IntentDataset(int_tr, tokenizer, max_len=64)
    int_va_ds = IntentDataset(int_va, tokenizer, max_len=64)

    def _int_collate(batch):
        xs, ys = zip(*batch)
        return pad_sequences(list(xs)), torch.tensor(list(ys), dtype=torch.long)

    int_tr_dl = DataLoader(int_tr_ds, batch_size=32, shuffle=True, collate_fn=_int_collate)
    int_va_dl = DataLoader(int_va_ds, batch_size=64, shuffle=False, collate_fn=_int_collate)
    opt_int = torch.optim.AdamW(int_model.parameters(), lr=8e-4, weight_decay=3e-2)
    int_epochs = 14
    sched_int = torch.optim.lr_scheduler.CosineAnnealingLR(opt_int, T_max=int_epochs)
    int_hist = {"train_loss": [], "val_loss": [], "val_acc": [], "val_macro_f1": []}
    best_int_f1 = -1.0
    best_int_state = None
    best_va_logits = None
    best_va_labels = None

    for ep in range(1, int_epochs + 1):
        int_model.train()
        tr_l = 0.0
        for xb, yb in int_tr_dl:
            xb, yb = xb.to(device), yb.to(device)
            opt_int.zero_grad()
            loss = F.cross_entropy(int_model(xb), yb, label_smoothing=0.05)
            loss.backward()
            opt_int.step()
            tr_l += float(loss.item()) * xb.size(0)
        sched_int.step()
        tr_l /= max(1, len(int_tr_ds))

        int_model.eval()
        va_l = 0.0
        logits_all, labels_all = [], []
        with torch.no_grad():
            for xb, yb in int_va_dl:
                xb, yb = xb.to(device), yb.to(device)
                lg = int_model(xb)
                va_l += float(F.cross_entropy(lg, yb).item()) * xb.size(0)
                logits_all.append(lg.cpu().numpy())
                labels_all.append(yb.cpu().numpy())
        va_l /= max(1, len(int_va_ds))
        va_logits = np.vstack(logits_all)
        va_labels = np.concatenate(labels_all)
        preds = va_logits.argmax(axis=1)
        acc = float(accuracy_score(va_labels, preds))
        mf1 = float(f1_score(va_labels, preds, average="macro", zero_division=0))
        int_hist["train_loss"].append(round(tr_l, 4))
        int_hist["val_loss"].append(round(va_l, 4))
        int_hist["val_acc"].append(round(acc, 4))
        int_hist["val_macro_f1"].append(round(mf1, 4))
        if mf1 > best_int_f1:
            best_int_f1 = mf1
            best_int_state = {k: v.cpu().clone() for k, v in int_model.state_dict().items()}
            best_va_logits = va_logits
            best_va_labels = va_labels
        print(f"  Epoch {ep:02d}/{int_epochs} | train_loss={tr_l:.4f} | val_loss={va_l:.4f} | val_acc={acc:.4f} | macro_f1={mf1:.4f}")

    int_temp = fit_temperature_softmax(best_va_logits, best_va_labels)
    cal_probs = torch.softmax(torch.tensor(best_va_logits) / int_temp, dim=-1).numpy()
    int_cm = confusion_matrix(best_va_labels, cal_probs.argmax(axis=1), labels=list(range(len(INTENT_LABELS)))).tolist()
    int_ece = compute_ece(cal_probs, best_va_labels)

    # Honest baseline: TF-IDF + Logistic Regression on exact same intent train/val
    lbl_map = {n: i for i, n in enumerate(INTENT_LABELS)}
    tf_int = TfidfVectorizer(ngram_range=(1, 2), max_features=6000)
    x_tr_tf = tf_int.fit_transform([r["query"] for r in int_tr])
    y_tr_tf = np.array([lbl_map[r["intent"]] for r in int_tr])
    x_va_tf = tf_int.transform([r["query"] for r in int_va])
    lr_int = LogisticRegression(max_iter=500).fit(x_tr_tf, y_tr_tf)
    lr_preds = lr_int.predict(x_va_tf)
    lr_acc = round(float(accuracy_score(best_va_labels, lr_preds)), 4)
    lr_f1 = round(float(f1_score(best_va_labels, lr_preds, average="macro", zero_division=0)), 4)

    torch.save(
        {"config": int_cfg, "temperature": int_temp, "state_dict": best_int_state},
        OUT_DIR / "intent_router.pt",
    )
    history["intent_router"] = int_hist
    print(f"  Intent Eval | LR Baseline Acc={lr_acc:.4f}, F1={lr_f1:.4f} | Neural Acc={accuracy_score(best_va_labels, cal_probs.argmax(axis=1)):.4f}, Macro-F1={best_int_f1:.4f}, ECE={int_ece:.4f}")

    # ------------------------------------------------------------------
    # Step 4: Cross-Encoder Sentence Ranker
    # ------------------------------------------------------------------
    print("\n[4/4] Training AyurSentenceCrossEncoder & AyurPointerGeneratorLLM...")
    ce_cfg = {"vocab_size": tokenizer.vocab_size, "d_model": 128, "nhead": 4, "num_layers": 2, "max_len": 128, "dropout": 0.1}
    ce_model = AyurSentenceCrossEncoder(**ce_cfg).to(device)
    sen_tr_ds = SentencePairDataset(sen_tr, tokenizer, max_len=128)
    sen_va_ds = SentencePairDataset(sen_va, tokenizer, max_len=128)

    def _ce_collate(batch):
        ids, segs, lbls, roles = zip(*batch)
        return (
            pad_sequences(list(ids)),
            pad_sequences(list(segs)),
            torch.tensor(list(lbls), dtype=torch.float32),
            torch.tensor(list(roles), dtype=torch.long),
        )

    ce_tr_dl = DataLoader(sen_tr_ds, batch_size=48, shuffle=True, collate_fn=_ce_collate)
    ce_va_dl = DataLoader(sen_va_ds, batch_size=64, shuffle=False, collate_fn=_ce_collate)
    opt_ce = torch.optim.AdamW(ce_model.parameters(), lr=4e-4, weight_decay=1e-2)
    ce_epochs = 8
    ce_hist = {"train_loss": [], "val_loss": [], "val_auc": [], "val_f1": []}
    best_ce_auc = -1.0
    best_ce_state = None
    best_ce_metrics: dict[str, Any] = {}

    for ep in range(1, ce_epochs + 1):
        ce_model.train()
        tr_l = 0.0
        for ib, sb, lb, rb in ce_tr_dl:
            ib, sb, lb, rb = ib.to(device), sb.to(device), lb.to(device), rb.to(device)
            opt_ce.zero_grad()
            rel_lg, role_lg = ce_model(ib, sb)
            loss = F.binary_cross_entropy_with_logits(rel_lg, lb) + 0.15 * F.cross_entropy(role_lg, rb)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(ce_model.parameters(), 1.0)
            opt_ce.step()
            tr_l += float(loss.item()) * ib.size(0)
        tr_l /= max(1, len(sen_tr_ds))

        ce_model.eval()
        va_l = 0.0
        probs_all, lbls_all, roles_pred, roles_true = [], [], [], []
        with torch.no_grad():
            for ib, sb, lb, rb in ce_va_dl:
                ib, sb, lb, rb = ib.to(device), sb.to(device), lb.to(device), rb.to(device)
                rel_lg, role_lg = ce_model(ib, sb)
                va_l += float(F.binary_cross_entropy_with_logits(rel_lg, lb).item()) * ib.size(0)
                probs_all.append(torch.sigmoid(rel_lg).cpu().numpy())
                lbls_all.append(lb.cpu().numpy())
                roles_pred.append(role_lg.argmax(dim=-1).cpu().numpy())
                roles_true.append(rb.cpu().numpy())
        va_l /= max(1, len(sen_va_ds))
        vp = np.concatenate(probs_all)
        vl = np.concatenate(lbls_all)
        auc = float(roc_auc_score(vl, vp))
        f1_val = float(f1_score(vl, (vp >= 0.5).astype(int), zero_division=0))
        role_acc = float(accuracy_score(np.concatenate(roles_true), np.concatenate(roles_pred)))
        ce_hist["train_loss"].append(round(tr_l, 4))
        ce_hist["val_loss"].append(round(va_l, 4))
        ce_hist["val_auc"].append(round(auc, 4))
        ce_hist["val_f1"].append(round(f1_val, 4))
        if auc > best_ce_auc:
            best_ce_auc = auc
            best_ce_state = {k: v.cpu().clone() for k, v in ce_model.state_dict().items()}
            best_ce_metrics = {"val_auc": round(auc, 4), "val_f1": round(f1_val, 4), "val_role_acc": round(role_acc, 4)}
        print(f"  CrossEncoder Epoch {ep:02d}/{ce_epochs} | train_loss={tr_l:.4f} | val_auc={auc:.4f} | f1={f1_val:.4f} | role_acc={role_acc:.4f}")

    torch.save({"config": ce_cfg, "state_dict": best_ce_state}, OUT_DIR / "cross_encoder.pt")
    history["cross_encoder"] = ce_hist

    # ------------------------------------------------------------------
    # Step 5: Pointer-Generator Copy Transformer Summarizer
    # ------------------------------------------------------------------
    pg_cfg = {
        "vocab_size": tokenizer.vocab_size,
        "d_model": 192,
        "nhead": 4,
        "num_layers": 2,
        "dim_ff": 384,
        "max_src_len": 256,
        "max_tgt_len": 128,
        "dropout": 0.1,
    }
    pg_model = AyurPointerGeneratorLLM(**pg_cfg).to(device)
    hum_tr_ds = PointerGenDataset(hum_tr, tokenizer, max_src=240, max_tgt=112)
    hum_va_ds = PointerGenDataset(hum_va, tokenizer, max_src=240, max_tgt=112)

    def _pg_collate(batch):
        srcs, tins, touts = zip(*batch)
        m_t = max(len(t) for t in tins)
        return pad_sequences(list(srcs)), pad_sequences(list(tins), max_len=m_t), pad_sequences(list(touts), max_len=m_t)

    pg_tr_dl = DataLoader(hum_tr_ds, batch_size=32, shuffle=True, collate_fn=_pg_collate)
    pg_va_dl = DataLoader(hum_va_ds, batch_size=32, shuffle=False, collate_fn=_pg_collate)
    opt_pg = torch.optim.AdamW(pg_model.parameters(), lr=5e-4, weight_decay=1e-2)
    pg_epochs = 10
    pg_hist = {"train_loss": [], "val_loss": [], "val_token_acc": [], "val_mean_copy_weight": []}
    best_pg_loss = float("inf")
    best_pg_state = None
    best_pg_metrics: dict[str, Any] = {}

    for ep in range(1, pg_epochs + 1):
        pg_model.train()
        tr_l = 0.0
        for sb, tib, tob in pg_tr_dl:
            sb, tib, tob = sb.to(device), tib.to(device), tob.to(device)
            opt_pg.zero_grad()
            log_probs, _ = pg_model(sb, tib)
            loss = F.nll_loss(log_probs.reshape(-1, pg_model.vocab_size), tob.reshape(-1), ignore_index=PAD_ID)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(pg_model.parameters(), 1.0)
            opt_pg.step()
            tr_l += float(loss.item()) * sb.size(0)
        tr_l /= max(1, len(hum_tr_ds))

        pg_model.eval()
        va_l = 0.0
        correct_toks = 0
        total_toks = 0
        copy_weights: list[float] = []
        with torch.no_grad():
            for sb, tib, tob in pg_va_dl:
                sb, tib, tob = sb.to(device), tib.to(device), tob.to(device)
                log_probs, p_gen = pg_model(sb, tib)
                va_l += float(F.nll_loss(log_probs.reshape(-1, pg_model.vocab_size), tob.reshape(-1), ignore_index=PAD_ID).item()) * sb.size(0)
                mask = tob != PAD_ID
                preds = log_probs.argmax(dim=-1)
                correct_toks += int(((preds == tob) & mask).sum().item())
                total_toks += int(mask.sum().item())
                copy_weights.append(float((1.0 - p_gen).mean().item()))
        va_l /= max(1, len(hum_va_ds))
        tok_acc = correct_toks / max(1, total_toks)
        mean_cw = float(np.mean(copy_weights)) if copy_weights else 0.0
        pg_hist["train_loss"].append(round(tr_l, 4))
        pg_hist["val_loss"].append(round(va_l, 4))
        pg_hist["val_token_acc"].append(round(tok_acc, 4))
        pg_hist["val_mean_copy_weight"].append(round(mean_cw, 4))
        if va_l < best_pg_loss:
            best_pg_loss = va_l
            best_pg_state = {k: v.cpu().clone() for k, v in pg_model.state_dict().items()}
            best_pg_metrics = {
                "val_loss": round(va_l, 4),
                "val_perplexity": round(math.exp(min(12.0, va_l)), 3),
                "val_token_acc": round(tok_acc, 4),
                "val_mean_copy_gate_weight": round(mean_cw, 4),
            }
        print(f"  PointerGen   Epoch {ep:02d}/{pg_epochs} | train_loss={tr_l:.4f} | val_loss={va_l:.4f} | tok_acc={tok_acc:.4f} | copy_wt={mean_cw:.3f}")

    torch.save({"config": pg_cfg, "state_dict": best_pg_state}, OUT_DIR / "pointer_gen.pt")
    history["pointer_generator"] = pg_hist

    elapsed_sec = round(time.perf_counter() - t_total_0, 2)

    # Save reports + SHA-256 manifest matching Phase 5 governance standards
    eval_report = {
        "model_version": "ayur-rag-scratch-v1.0",
        "trained_at": datetime.now(timezone.utc).isoformat(),
        "seed": seed,
        "device": str(device),
        "device_name": torch.cuda.get_device_name(0) if device.type == "cuda" else "cpu",
        "zero_pretrained_weights": True,
        "training_seconds": elapsed_sec,
        "vocab_size": tokenizer.vocab_size,
        "retrieval": ret_eval,
        "intent_router": {
            "classes": INTENT_LABELS,
            "tfidf_logreg_baseline": {"accuracy": lr_acc, "macro_f1": lr_f1},
            "neural_router": {
                "accuracy": round(float(accuracy_score(best_va_labels, cal_probs.argmax(axis=1))), 4),
                "macro_f1": round(best_int_f1, 4),
                "temperature": int_temp,
                "ece": int_ece,
                "confusion_matrix": int_cm,
            },
        },
        "cross_encoder": best_ce_metrics,
        "pointer_generator": best_pg_metrics,
    }
    model_card = {
        "model_name": "ayur_rag_scratch",
        "model_version": "ayur-rag-scratch-v1.0",
        "architecture": "AyurSubwordTokenizer + AyurBiEncoder1024 + AyurIntentRouterNet + AyurSentenceCrossEncoder + Copy-Guarded AyurPointerGeneratorLLM",
        "zero_pretrained_weights": True,
        "device_name": eval_report["device_name"],
        "seed": seed,
        "vocab_size": tokenizer.vocab_size,
        "dataset_dir": str(DATASET_DIR.relative_to(REPO_ROOT)),
        "hallucination_guard": "Copy-Guard Numeric/Entity/Source Verifier + Cross-Encoder Discourse Fallback",
    }

    (OUT_DIR / "evaluation_report.json").write_text(json.dumps(eval_report, indent=2), encoding="utf-8")
    (OUT_DIR / "training_history.json").write_text(json.dumps(history, indent=2), encoding="utf-8")
    (OUT_DIR / "model_card.json").write_text(json.dumps(model_card, indent=2), encoding="utf-8")

    manifest = {
        "model_name": "ayur_rag_scratch",
        "model_version": "ayur-rag-scratch-v1.0",
        "zero_pretrained_weights": True,
        "created_at": eval_report["trained_at"],
        "files": {
            "tokenizer_json": {"path": "tokenizer.json", "sha256": sha256_file(OUT_DIR / "tokenizer.json")},
            "bi_encoder_pt": {"path": "bi_encoder.pt", "sha256": sha256_file(OUT_DIR / "bi_encoder.pt")},
            "intent_router_pt": {"path": "intent_router.pt", "sha256": sha256_file(OUT_DIR / "intent_router.pt")},
            "cross_encoder_pt": {"path": "cross_encoder.pt", "sha256": sha256_file(OUT_DIR / "cross_encoder.pt")},
            "pointer_gen_pt": {"path": "pointer_gen.pt", "sha256": sha256_file(OUT_DIR / "pointer_gen.pt")},
        },
    }
    (OUT_DIR / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"\n[DONE] Saved complete from-scratch RAG bundle in {OUT_DIR} ({elapsed_sec}s)")
    return eval_report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--device", default="auto", choices=["auto", "cuda", "cpu"])
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    train_all(device_str=args.device, seed=args.seed)


if __name__ == "__main__":
    main()
