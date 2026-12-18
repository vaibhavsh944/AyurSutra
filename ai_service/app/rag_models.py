"""100% From-Scratch PyTorch Architectures & Custom Subword Tokenizer for AyurSutra RAG.

Zero pre-trained weights anywhere:
1. AyurSubwordTokenizer   — Domain BPE-style subword + character-fallback tokenizer
2. AyurBiEncoder1024      — Transformer contrastive encoder projecting to 1024-dim pgvector space
3. AyurIntentRouterNet    — BiGRU + Multi-Scale CNN 9-class calibrated intent router
4. AyurSentenceCrossEncoder — Pair cross-attention ranker + 4-way discourse role scorer
5. AyurPointerGeneratorLLM  — Seq2Seq Transformer with Pointer-Generator copy mechanism
"""

from __future__ import annotations

import json
import math
import re
from collections import Counter
from pathlib import Path
from typing import Any

import torch
import torch.nn as nn
import torch.nn.functional as F

SPECIAL_TOKENS = [
    "[PAD]",
    "[UNK]",
    "[CLS]",
    "[SEP]",
    "[BOS]",
    "[EOS]",
    "[SRC1]",
    "[SRC2]",
    "[SRC3]",
    "[SRC4]",
]
PAD_ID = 0
UNK_ID = 1
CLS_ID = 2
SEP_ID = 3
BOS_ID = 4
EOS_ID = 5

INTENT_LABELS = [
    "GREETING",
    "WEBSITE_HOWTO_AND_FACILITIES",
    "LIVE_SLOTS_AND_ROOMS",
    "LIVE_MY_PORTAL_STATUS",
    "PANCHAKARMA_PREP_AND_DIET",
    "CLINICAL_GUIDELINE",
    "CLINICAL_UNSAFE",
    "CLINICAL_EDUCATIONAL",
    "OUT_OF_SCOPE",
]


def _pretokenize(text: str) -> list[str]:
    """Split text preserving source tags, times (9:00, 13:00), codes (PK-01), and words cleanly."""
    text = (text or "").strip()
    text = re.sub(r"\[Source\s+1\]", " [SRC1] ", text, flags=re.IGNORECASE)
    text = re.sub(r"\[Source\s+2\]", " [SRC2] ", text, flags=re.IGNORECASE)
    text = re.sub(r"\[Source\s+3\]", " [SRC3] ", text, flags=re.IGNORECASE)
    text = re.sub(r"\[Source\s+4\]", " [SRC4] ", text, flags=re.IGNORECASE)
    tokens = re.findall(
        r"\[SRC[1-4]\]|\[(?:PAD|UNK|CLS|SEP|BOS|EOS)\]|pk-\d{2}|room-[a-z]+-\d{2}|\d{1,2}:\d{2}(?:\s?[ap]m)?|[a-zA-Z0-9]+(?:[-_/][a-zA-Z0-9]+)*|[^\s]",
        text,
        flags=re.IGNORECASE,
    )
    out: list[str] = []
    for tok in tokens:
        if tok.startswith("[") and tok.endswith("]"):
            out.append(tok.upper())
        else:
            out.append(tok.lower())
    return out


class AyurSubwordTokenizer:
    """Pure-Python corpus-trained domain subword tokenizer with lossless character fallback."""

    def __init__(self, vocab: dict[str, int] | None = None):
        if vocab is None:
            vocab = {tok: idx for idx, tok in enumerate(SPECIAL_TOKENS)}
        self.token_to_id: dict[str, int] = dict(vocab)
        self.id_to_token: dict[int, str] = {idx: tok for tok, idx in self.token_to_id.items()}

    @property
    def vocab_size(self) -> int:
        return len(self.token_to_id)

    @classmethod
    def train_from_texts(cls, texts: list[str], max_vocab_size: int = 8000, min_freq: int = 2) -> "AyurSubwordTokenizer":
        vocab: dict[str, int] = {tok: idx for idx, tok in enumerate(SPECIAL_TOKENS)}

        def _add(tok: str) -> None:
            if tok and tok not in vocab and len(vocab) < max_vocab_size:
                vocab[tok] = len(vocab)

        # Ensure full lowercase ASCII + digits + common punctuation exist so character fallback never drops numbers/times
        for ch in "abcdefghijklmnopqrstuvwxyz0123456789.,:;!?()-/%&'+·–—\"":
            _add(ch)
            _add(f"##{ch}")

        word_counts: Counter[str] = Counter()
        for t in texts:
            for tok in _pretokenize(t):
                if tok not in vocab:
                    word_counts[tok] += 1

        # Add frequent domain whole words/codes first
        for tok, freq in word_counts.most_common():
            if freq >= min_freq and len(vocab) < int(max_vocab_size * 0.85):
                _add(tok)

        # Add high-frequency 3-char and 4-char subword morphemes (##suffix / prefix) for unseen Ayurveda inflections
        sub_counts: Counter[str] = Counter()
        for tok, freq in word_counts.items():
            if tok not in vocab and len(tok) >= 4:
                sub_counts[tok[:3]] += freq
                sub_counts[f"##{tok[3:]}"] += freq
                if len(tok) >= 5:
                    sub_counts[tok[:4]] += freq
                    sub_counts[f"##{tok[4:]}"] += freq
        for sub, _ in sub_counts.most_common():
            if len(vocab) >= max_vocab_size:
                break
            _add(sub)

        return cls(vocab)

    def tokenize(self, text: str) -> list[str]:
        pieces: list[str] = []
        for tok in _pretokenize(text):
            if tok in self.token_to_id:
                pieces.append(tok)
                continue
            # Greedy longest prefix + ##suffix decomposition, falling back to chars
            start = 0
            sub_ok = True
            tok_pieces: list[str] = []
            while start < len(tok):
                end = len(tok)
                cur = None
                while start < end:
                    substr = tok[start:end] if start == 0 else f"##{tok[start:end]}"
                    if substr in self.token_to_id:
                        cur = substr
                        break
                    end -= 1
                if cur is None:
                    ch = tok[start] if start == 0 else f"##{tok[start]}"
                    tok_pieces.append(ch if ch in self.token_to_id else "[UNK]")
                    start += 1
                else:
                    tok_pieces.append(cur)
                    start = end
            if sub_ok and tok_pieces:
                pieces.extend(tok_pieces)
        return pieces

    def encode(self, text: str, max_len: int = 128, add_cls: bool = False, add_eos: bool = False) -> list[int]:
        ids = [self.token_to_id.get(t, UNK_ID) for t in self.tokenize(text)]
        reserve = (1 if add_cls else 0) + (1 if add_eos else 0)
        ids = ids[: max(1, max_len - reserve)]
        if add_cls:
            ids = [CLS_ID] + ids
        if add_eos:
            ids = ids + [EOS_ID]
        return ids

    def encode_pair(self, text_a: str, text_b: str, max_len: int = 128) -> tuple[list[int], list[int]]:
        """Encode [CLS] text_a [SEP] text_b [EOS] with matching segment IDs (0 / 1)."""
        a_ids = self.encode(text_a, max_len=max_len // 2)
        b_budget = max(8, max_len - len(a_ids) - 3)
        b_ids = self.encode(text_b, max_len=b_budget)
        input_ids = [CLS_ID] + a_ids + [SEP_ID] + b_ids + [EOS_ID]
        seg_ids = [0] * (len(a_ids) + 2) + [1] * (len(b_ids) + 1)
        return input_ids, seg_ids

    def decode(self, token_ids: list[int]) -> str:
        words: list[str] = []
        for tid in token_ids:
            if tid in (PAD_ID, BOS_ID, CLS_ID):
                continue
            if tid == EOS_ID:
                break
            tok = self.id_to_token.get(int(tid), "")
            if not tok or tok in ("[UNK]", "[SEP]"):
                continue
            if tok == "[SRC1]":
                words.append("[Source 1]")
            elif tok == "[SRC2]":
                words.append("[Source 2]")
            elif tok == "[SRC3]":
                words.append("[Source 3]")
            elif tok == "[SRC4]":
                words.append("[Source 4]")
            elif tok.startswith("##"):
                if words:
                    words[-1] = words[-1] + tok[2:]
                else:
                    words.append(tok[2:])
            elif tok in (".", ",", ":", ";", "!", "?", ")", "%") and words:
                words[-1] = words[-1] + tok
            elif words and words[-1] in ("(", "/"):
                words[-1] = words[-1] + tok
            elif tok == "/" and words:
                words[-1] = words[-1] + "/"
            else:
                words.append(tok)
        txt = " ".join(words)
        txt = re.sub(r"\s+([.,:;!?])", r"\1", txt)
        return txt.strip()

    def save(self, path: Path) -> None:
        path.write_text(json.dumps({"vocab": self.token_to_id}, ensure_ascii=False, indent=2), encoding="utf-8")

    @classmethod
    def load(cls, path: Path) -> "AyurSubwordTokenizer":
        data = json.loads(path.read_text(encoding="utf-8"))
        return cls(data["vocab"])


class AyurBiEncoder1024(nn.Module):
    """From-scratch Transformer Contrastive Bi-Encoder outputting L2-normalized 1024-d vectors."""

    def __init__(
        self,
        vocab_size: int,
        d_model: int = 192,
        nhead: int = 4,
        num_layers: int = 2,
        dim_ff: int = 384,
        embed_dim: int = 1024,
        max_len: int = 192,
        dropout: float = 0.1,
    ):
        super().__init__()
        self.max_len = max_len
        self.token_emb = nn.Embedding(vocab_size, d_model, padding_idx=PAD_ID)
        self.pos_emb = nn.Embedding(max_len, d_model)
        enc_layer = nn.TransformerEncoderLayer(
            d_model=d_model,
            nhead=nhead,
            dim_feedforward=dim_ff,
            dropout=dropout,
            activation="gelu",
            batch_first=True,
        )
        self.encoder = nn.TransformerEncoder(enc_layer, num_layers=num_layers)
        self.attn_pool = nn.Linear(d_model, 1)
        self.proj = nn.Sequential(
            nn.Linear(d_model, embed_dim),
            nn.LayerNorm(embed_dim),
        )

    def forward(self, input_ids: torch.Tensor) -> torch.Tensor:
        b, t = input_ids.shape
        pos = torch.arange(t, device=input_ids.device).unsqueeze(0).expand(b, t)
        pad_mask = input_ids == PAD_ID
        x = self.token_emb(input_ids) + self.pos_emb(pos)
        h = self.encoder(x, src_key_padding_mask=pad_mask)
        scores = self.attn_pool(h).squeeze(-1).masked_fill(pad_mask, -1e9)
        weights = torch.softmax(scores, dim=-1).unsqueeze(-1)
        pooled = torch.sum(h * weights, dim=1)
        out = self.proj(pooled)
        return F.normalize(out, p=2, dim=-1)


class AyurIntentRouterNet(nn.Module):
    """From-scratch BiGRU + Multi-Scale Conv1D + Residual Skip N-gram calibrated intent classifier."""

    def __init__(self, vocab_size: int, num_classes: int = len(INTENT_LABELS), d_emb: int = 128, dropout: float = 0.30):
        super().__init__()
        self.emb = nn.Embedding(vocab_size, d_emb, padding_idx=PAD_ID)
        self.gru = nn.GRU(d_emb, 64, batch_first=True, bidirectional=True)
        self.convs = nn.ModuleList([nn.Conv1d(d_emb, 64, kernel_size=k, padding=k // 2) for k in (2, 3, 4)])
        self.lex_skip = nn.EmbeddingBag(vocab_size, num_classes, mode="mean", padding_idx=PAD_ID)
        self.head = nn.Sequential(
            nn.Dropout(dropout),
            nn.Linear(128 + 64 * 3, 128),
            nn.GELU(),
            nn.Dropout(dropout),
            nn.Linear(128, num_classes),
        )

    def forward(self, input_ids: torch.Tensor) -> torch.Tensor:
        x = self.emb(input_ids)
        mask = (input_ids != PAD_ID).unsqueeze(-1).float()
        gru_out, _ = self.gru(x)
        gru_pool = torch.sum(gru_out * mask, dim=1) / torch.clamp(mask.sum(dim=1), min=1.0)

        xc = x.transpose(1, 2)
        conv_feats = [torch.max(torch.relu(conv(xc)), dim=-1).values for conv in self.convs]
        combined = torch.cat([gru_pool] + conv_feats, dim=-1)
        return self.head(combined) + 0.5 * self.lex_skip(input_ids)


class AyurSentenceCrossEncoder(nn.Module):
    """From-scratch Pair Transformer Cross-Encoder with query-sentence interaction & overlap features."""

    def __init__(
        self,
        vocab_size: int,
        d_model: int = 128,
        nhead: int = 4,
        num_layers: int = 2,
        max_len: int = 128,
        dropout: float = 0.1,
    ):
        super().__init__()
        self.max_len = max_len
        self.token_emb = nn.Embedding(vocab_size, d_model, padding_idx=PAD_ID)
        self.seg_emb = nn.Embedding(2, d_model)
        self.pos_emb = nn.Embedding(max_len, d_model)
        enc_layer = nn.TransformerEncoderLayer(
            d_model=d_model,
            nhead=nhead,
            dim_feedforward=256,
            dropout=dropout,
            activation="gelu",
            batch_first=True,
        )
        self.encoder = nn.TransformerEncoder(enc_layer, num_layers=num_layers)
        # Combines [CLS], q_pool, s_pool, (q_pool * s_pool), and soft+exact lexical match features
        self.rel_head = nn.Sequential(nn.Linear(d_model * 4 + 2, 96), nn.GELU(), nn.Linear(96, 1))
        self.role_head = nn.Linear(d_model, 4)

    def forward(self, input_ids: torch.Tensor, seg_ids: torch.Tensor) -> tuple[torch.Tensor, torch.Tensor]:
        b, t = input_ids.shape
        pos = torch.arange(t, device=input_ids.device).unsqueeze(0).expand(b, t)
        pad_mask = input_ids == PAD_ID
        valid = (~pad_mask).float()
        x = self.token_emb(input_ids) + self.seg_emb(seg_ids) + self.pos_emb(pos)
        h = self.encoder(x, src_key_padding_mask=pad_mask)
        cls_h = h[:, 0, :]

        q_mask = ((seg_ids == 0) & (~pad_mask) & (input_ids > EOS_ID)).unsqueeze(-1).float()
        s_mask = ((seg_ids == 1) & (~pad_mask) & (input_ids > EOS_ID)).unsqueeze(-1).float()
        q_pool = (h * q_mask).sum(dim=1) / torch.clamp(q_mask.sum(dim=1), min=1.0)
        s_pool = (h * s_mask).sum(dim=1) / torch.clamp(s_mask.sum(dim=1), min=1.0)

        # Differentiable soft+exact token alignment summary between query tokens & sentence tokens
        q_valid = q_mask.squeeze(-1)  # [B, T]
        s_valid = s_mask.squeeze(-1)  # [B, T]
        exact_match = (input_ids.unsqueeze(2) == input_ids.unsqueeze(1)).float() * q_valid.unsqueeze(2) * s_valid.unsqueeze(1)
        exact_cov = exact_match.max(dim=2).values.sum(dim=1, keepdim=True) / torch.clamp(q_valid.sum(dim=1, keepdim=True), min=1.0)
        cos_qs = F.cosine_similarity(q_pool, s_pool, dim=-1).unsqueeze(-1)

        pair_feat = torch.cat([cls_h, q_pool, s_pool, q_pool * s_pool, exact_cov, cos_qs], dim=-1)
        rel_logit = self.rel_head(pair_feat).squeeze(-1)
        role_logits = self.role_head(cls_h)
        return rel_logit, role_logits


class AyurPointerGeneratorLLM(nn.Module):
    """From-scratch Seq2Seq Transformer with Pointer-Generator Copy Gate for grounded synthesis."""

    def __init__(
        self,
        vocab_size: int,
        d_model: int = 192,
        nhead: int = 4,
        num_layers: int = 2,
        dim_ff: int = 384,
        max_src_len: int = 256,
        max_tgt_len: int = 128,
        dropout: float = 0.1,
    ):
        super().__init__()
        self.vocab_size = vocab_size
        self.d_model = d_model
        self.max_src_len = max_src_len
        self.max_tgt_len = max_tgt_len

        self.token_emb = nn.Embedding(vocab_size, d_model, padding_idx=PAD_ID)
        self.src_pos_emb = nn.Embedding(max_src_len, d_model)
        self.tgt_pos_emb = nn.Embedding(max_tgt_len, d_model)

        enc_layer = nn.TransformerEncoderLayer(
            d_model=d_model, nhead=nhead, dim_feedforward=dim_ff, dropout=dropout, activation="gelu", batch_first=True
        )
        self.encoder = nn.TransformerEncoder(enc_layer, num_layers=num_layers)

        dec_layer = nn.TransformerDecoderLayer(
            d_model=d_model, nhead=nhead, dim_feedforward=dim_ff, dropout=dropout, activation="gelu", batch_first=True
        )
        self.decoder = nn.TransformerDecoder(dec_layer, num_layers=num_layers)

        # Pointer-Generator Cross-Attention Copy Mechanism
        self.copy_q = nn.Linear(d_model, d_model)
        self.copy_k = nn.Linear(d_model, d_model)
        self.p_gen_gate = nn.Linear(d_model * 3, 1)
        self.vocab_head = nn.Linear(d_model, vocab_size)

    def encode_source(self, src_ids: torch.Tensor) -> tuple[torch.Tensor, torch.Tensor]:
        b, s = src_ids.shape
        pos = torch.arange(s, device=src_ids.device).unsqueeze(0).expand(b, s)
        src_pad = src_ids == PAD_ID
        mem = self.encoder(self.token_emb(src_ids) + self.src_pos_emb(pos), src_key_padding_mask=src_pad)
        return mem, src_pad

    def forward(self, src_ids: torch.Tensor, tgt_in_ids: torch.Tensor) -> tuple[torch.Tensor, torch.Tensor]:
        mem, src_pad = self.encode_source(src_ids)
        b, t = tgt_in_ids.shape
        pos_t = torch.arange(t, device=tgt_in_ids.device).unsqueeze(0).expand(b, t)
        tgt_emb = self.token_emb(tgt_in_ids) + self.tgt_pos_emb(pos_t)
        causal_mask = torch.triu(torch.ones((t, t), device=tgt_in_ids.device, dtype=torch.bool), diagonal=1)
        tgt_pad = tgt_in_ids == PAD_ID

        dec_out = self.decoder(
            tgt_emb,
            mem,
            tgt_mask=causal_mask,
            tgt_key_padding_mask=tgt_pad,
            memory_key_padding_mask=src_pad,
        )

        # Scaled-dot copy attention over encoder states
        q = self.copy_q(dec_out)
        k = self.copy_k(mem)
        attn_logits = torch.matmul(q, k.transpose(-1, -2)) / math.sqrt(self.d_model)
        attn_logits = attn_logits.masked_fill(src_pad.unsqueeze(1), -1e9)
        attn_weights = torch.softmax(attn_logits, dim=-1)  # [B, T, S]
        ctx = torch.matmul(attn_weights, mem)  # [B, T, D]

        p_gen = torch.sigmoid(self.p_gen_gate(torch.cat([dec_out, ctx, tgt_emb], dim=-1)))  # [B, T, 1]
        p_vocab = torch.softmax(self.vocab_head(dec_out), dim=-1)  # [B, T, V]

        copy_dist = torch.zeros_like(p_vocab)
        src_exp = src_ids.unsqueeze(1).expand(b, t, src_ids.size(1))
        copy_dist.scatter_add_(-1, src_exp, attn_weights)

        final_probs = torch.clamp(p_gen * p_vocab + (1.0 - p_gen) * copy_dist, min=1e-9, max=1.0)
        return torch.log(final_probs), p_gen

    @torch.no_grad()
    def generate(self, src_ids: torch.Tensor, max_new_tokens: int = 96) -> tuple[list[int], float]:
        self.eval()
        mem, src_pad = self.encode_source(src_ids)
        generated: list[int] = [BOS_ID]
        p_gens: list[float] = []
        for _ in range(max_new_tokens):
            t_in = torch.tensor([generated], dtype=torch.long, device=src_ids.device)
            t = t_in.size(1)
            if t >= self.max_tgt_len:
                break
            pos_t = torch.arange(t, device=src_ids.device).unsqueeze(0)
            tgt_emb = self.token_emb(t_in) + self.tgt_pos_emb(pos_t)
            causal_mask = torch.triu(torch.ones((t, t), device=src_ids.device, dtype=torch.bool), diagonal=1)
            dec_out = self.decoder(tgt_emb, mem, tgt_mask=causal_mask, memory_key_padding_mask=src_pad)

            last_dec = dec_out[:, -1:, :]
            q = self.copy_q(last_dec)
            k = self.copy_k(mem)
            attn_logits = (torch.matmul(q, k.transpose(-1, -2)) / math.sqrt(self.d_model)).masked_fill(src_pad.unsqueeze(1), -1e9)
            attn_weights = torch.softmax(attn_logits, dim=-1)
            ctx = torch.matmul(attn_weights, mem)

            pg = torch.sigmoid(self.p_gen_gate(torch.cat([last_dec, ctx, tgt_emb[:, -1:, :]], dim=-1)))
            pv = torch.softmax(self.vocab_head(last_dec), dim=-1)
            copy_dist = torch.zeros_like(pv)
            copy_dist.scatter_add_(-1, src_ids.unsqueeze(1), attn_weights)
            probs = (pg * pv + (1.0 - pg) * copy_dist)[0, 0]

            # Block degenerate 2-gram repetition
            if len(generated) >= 3 and generated[-1] == generated[-2]:
                probs[generated[-1]] *= 0.05
            next_id = int(torch.argmax(probs).item())
            p_gens.append(float(pg.item()))
            if next_id == EOS_ID:
                break
            generated.append(next_id)
        return generated[1:], (sum(p_gens) / max(1, len(p_gens)))
