"""Persistent bid section plan adapted to AIQuote from OpenBidKit's outline workflow.

Section identity is derived from source evidence and does not change when a user
reorders chapters. Display numbers are assigned separately.
"""
from __future__ import annotations

import hashlib
import re


def stable_id(kind: str, value: str) -> str:
    normalized = re.sub(r"\s+", " ", value).strip()
    return hashlib.sha256(f"{kind}\0{normalized}".encode("utf-8")).hexdigest()[:20]


def make_outline(classified: list[dict], technical: list[dict]) -> dict:
    groups = [
        ("商务标", ("rejection", "evidence_rule")),
        ("技术标", ("technical_action",)),
        ("资格审查文件", ("qualification", "proof_scoring")),
        ("报价函", ("price_rule",)),
        ("偏离表", ()),
    ]
    nodes = []
    for category, roles in groups:
        children = []
        rows = classified if category == "偏离表" else [r for r in classified if r["role"] in roles]
        for row in rows:
            if row["role"] in ("score_header", "score_band"):
                continue
            req_id = row["requirement_id"]
            source = row.get("source_pages", [])
            material = row.get("material_matches", [])
            draft = row.get("draft", "")
            state = ("draft_ready" if category == "技术标"
                     and (row.get('technical_section_ids') or (draft and not draft.startswith("【")))
                     else "needs_review")
            children.append({
                "id": stable_id(category, req_id),
                "requirement_id": req_id,
                "title": row["text"][:90],
                "content_mode": "ai_generate" if category == "技术标" else "material_response",
                "status": state,
                "source_pages": source,
                "material_ids": [m["id"] for m in material],
                "draft": draft if category == "技术标" else "",
                "technical_section_ids": row.get('technical_section_ids', []),
                "issues": [] if material or category == "技术标" else ["未找到对应材料候选"],
            })
        for index, child in enumerate(children, 1):
            child["number"] = str(index)
        nodes.append({"id": stable_id("volume", category), "title": category, "children": children})
    return {"schema_version": 1, "volumes": nodes, "review_status": "pending_human_review"}
