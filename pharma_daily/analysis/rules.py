from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from urllib.parse import urlsplit, urlunsplit

from pharma_daily.models import DealEvent, Document, Evidence, RejectedDocument
from pharma_daily.text import contains_any, normalize_text, truncate


VALID_CATEGORIES = {"国内交易", "国外交易", "收并购", "融资", "待分类"}
EMPTY_VALUES = {"", "待核验", "未识别", "未披露", "undisclosed", "n/a", "/"}


@dataclass
class RuleResult:
    document: Document
    relevant: bool
    reason: str
    score: int
    event: DealEvent | None = None
    rejected: RejectedDocument | None = None


def evaluate_document(document: Document, filter_config: dict[str, Any]) -> RuleResult:
    hints = document.hints or {}
    text = " ".join(
        [
            document.title,
            document.summary,
            document.body,
            document.company,
        ]
    )
    deal_hits = contains_any(text, filter_config.get("deal_terms", []))
    asset_hits = contains_any(text, filter_config.get("asset_terms", []))
    exclude_hits = contains_any(text, filter_config.get("exclude_terms", []))
    weak_deal_terms = set(filter_config.get("weak_deal_terms", []))
    broad_asset_terms = set(filter_config.get("broad_asset_terms", []))
    strong_deal_hits = [term for term in deal_hits if term not in weak_deal_terms]
    specific_asset_hits = [term for term in asset_hits if term not in broad_asset_terms]

    if hints.get("relevant") is False:
        reason = str(hints.get("reason") or "AI 判定不属于目标范围")
        return _rejected(document, reason, len(deal_hits) + len(asset_hits) - len(exclude_hits))

    if exclude_hits and not (hints.get("relevant") is True and hints.get("deal_type")):
        return _rejected(
            document,
            "命中排除范围：" + "、".join(exclude_hits[:4]),
            2 * len(deal_hits) + len(asset_hits) - 6 * len(exclude_hits),
        )

    has_ai_extraction = bool(
        hints.get("deal_type")
        or (
            hints.get("asset")
            and (hints.get("licensor") or hints.get("licensee"))
        )
    )
    if not deal_hits and not has_ai_extraction:
        return _rejected(
            document,
            "未发现交易或合作关键词",
            len(asset_hits) - len(exclude_hits),
        )
    if not asset_hits and not has_ai_extraction and not hints.get("company"):
        return _rejected(
            document,
            "未发现治疗性药物资产线索",
            len(deal_hits) - len(exclude_hits),
        )
    if (
        deal_hits
        and not strong_deal_hits
        and not specific_asset_hits
        and not has_ai_extraction
    ):
        return _rejected(
            document,
            "仅命中一般合作和泛医药公司名称，未发现具体药物资产交易",
            len(deal_hits) + len(asset_hits) - len(exclude_hits),
        )

    category = _classify(document, hints, filter_config)
    primary_kinds = set(filter_config.get("primary_source_kinds", []))
    primary = document.source_kind in primary_kinds
    score = (
        3 * len(deal_hits)
        + 4 * len(asset_hits)
        - 6 * len(exclude_hits)
        + (5 if primary else 0)
        + int(float(hints.get("confidence") or 0) * 5)
    )
    event = _to_event(document, category, score, primary)
    return RuleResult(
        document=document,
        relevant=True,
        reason="命中交易和治疗性药物资产范围",
        score=score,
        event=event,
    )


def _to_event(document: Document, category: str, score: int, primary: bool) -> DealEvent:
    hints = document.hints or {}
    title = document.title.strip() or "未命名交易"
    summary = truncate(document.summary, 420)
    transaction = str(hints.get("transaction") or "").strip()
    if not transaction:
        transaction = title
        if summary and normalize_text(summary) != normalize_text(title):
            transaction = f"{title}：{summary}"

    quote = str(hints.get("evidence_quote") or "").strip()
    if not quote:
        quote = truncate(summary or title, 360)

    evidence = Evidence(
        source_name=document.source_name,
        url=document.url,
        title=document.title,
        quote=quote,
        published_at=document.published_at,
    )
    event_id = _event_id(document.url, title)
    return DealEvent(
        event_id=event_id,
        category=category,
        announcement_at=document.published_at,
        licensor=_field(hints.get("licensor"), document.company, "未识别"),
        licensee=_field(hints.get("licensee"), "", "未识别"),
        transaction=transaction,
        asset=_field(hints.get("asset"), "", "待核验"),
        indication=_field(hints.get("indication"), "", "待核验"),
        amount=_field(hints.get("amount"), extract_amount(transaction), "未披露"),
        region_stage=_field(hints.get("region_stage"), "", "待核验"),
        notes=_field(
            hints.get("notes"),
            "",
            "自动候选；请打开来源核验完整条款。",
        ),
        status="confirmed" if primary else "reported",
        score=score,
        source_urls=[document.url],
        evidence=[evidence],
        source_kinds=[document.source_kind],
    )


def _classify(
    document: Document,
    hints: dict[str, Any],
    filter_config: dict[str, Any],
) -> str:
    hint_category = str(hints.get("deal_type") or "").strip()
    if hint_category in VALID_CATEGORIES:
        return hint_category

    text = f"{document.title} {document.summary}"
    if contains_any(text, filter_config.get("financing_terms", [])):
        return "融资"
    if contains_any(text, filter_config.get("acquisition_terms", [])):
        return "收并购"
    if document.source_kind in {"hkex", "cninfo"}:
        return "国内交易"
    if contains_any(text, filter_config.get("domestic_markers", [])):
        return "国内交易"
    return "国外交易"


def _rejected(document: Document, reason: str, score: int) -> RuleResult:
    rejected = RejectedDocument(
        title=document.title,
        url=document.url,
        source_name=document.source_name,
        reason=reason,
        published_at=document.published_at,
    )
    return RuleResult(
        document=document,
        relevant=False,
        reason=reason,
        score=score,
        rejected=rejected,
    )


def _field(value: Any, fallback: Any, default: str) -> str:
    for candidate in (value, fallback):
        text = str(candidate or "").strip()
        if text and text.lower() not in EMPTY_VALUES:
            return text
    return default


def extract_amount(value: str) -> str:
    patterns = [
        r"(?:US\$|USD|\$)\s*\d[\d,.]*(?:\s*(?:million|billion|m|bn))?",
        r"(?:HK\$|HKD)\s*\d[\d,.]*(?:\s*(?:million|billion|m|bn))?",
        r"(?:RMB|CNY|人民币|人民幣|¥)\s*\d[\d,.]*(?:\s*(?:亿元|萬元|万元|百萬|百万|亿|億))?",
        r"\d[\d,.]*\s*(?:million|billion)",
        r"\d[\d,.]*\s*(?:亿|億|万|萬|千)?\s*(?:美元|港元|人民币|人民幣)",
    ]
    found: list[str] = []
    for pattern in patterns:
        for match in re.findall(pattern, value, flags=re.IGNORECASE):
            cleaned = re.sub(r"\s+", " ", match).strip()
            if cleaned not in found:
                found.append(cleaned)
    return "；".join(found[:3])


def _event_id(url: str, title: str) -> str:
    canonical = canonicalize_url(url)
    digest = hashlib.sha1(f"{canonical}\0{normalize_text(title)}".encode("utf-8")).hexdigest()
    return digest[:16]


def canonicalize_url(url: str) -> str:
    parts = urlsplit((url or "").strip())
    netloc = parts.netloc.lower()
    if netloc.startswith("www."):
        netloc = netloc[4:]
    query = parts.query
    if any(token in (parts.path or "").lower() for token in ("notices", "news-releases", "articles")):
        query = ""
    return urlunsplit((parts.scheme.lower(), netloc, parts.path, query, ""))
