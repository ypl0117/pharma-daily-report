from __future__ import annotations

import re
from dataclasses import dataclass

from pharma_daily.analysis.rules import EMPTY_VALUES, canonicalize_url
from pharma_daily.models import DealEvent
from pharma_daily.text import jaccard, normalize_text, title_ngrams


@dataclass
class _EventItem:
    event: DealEvent
    title_tokens: object
    entity_asset_key: tuple[str, str]
    asset_code: str
    deal_signatures: frozenset[str]


def cluster_events(events: list[DealEvent]) -> list[DealEvent]:
    if not events:
        return []
    items = [
        _EventItem(
            event=event,
            title_tokens=title_ngrams(event.transaction),
            entity_asset_key=(
                normalize_text(event.licensor),
                normalize_text(event.asset),
            ),
            asset_code=_asset_code(event.asset),
            deal_signatures=_deal_signatures(event.transaction),
        )
        for event in events
    ]
    clusters: list[list[_EventItem]] = []
    for item in items:
        matched_cluster: list[_EventItem] | None = None
        for cluster in clusters:
            if any(_similar(item, existing) for existing in cluster):
                matched_cluster = cluster
                break
        if matched_cluster is None:
            clusters.append([item])
        else:
            matched_cluster.append(item)

    merged = [_merge_cluster(cluster) for cluster in clusters]
    merged.sort(
        key=lambda event: (
            event.status == "confirmed",
            event.score,
            event.announcement_at or event._utc_epoch(),
        ),
        reverse=True,
    )
    return merged


def _similar(left: _EventItem, right: _EventItem) -> bool:
    left_event = left.event
    right_event = right.event
    if canonicalize_url(left_event.source_urls[0] if left_event.source_urls else "") == canonicalize_url(
        right_event.source_urls[0] if right_event.source_urls else ""
    ):
        if left_event.source_urls and right_event.source_urls:
            return True
    if (
        left.entity_asset_key[0] not in EMPTY_VALUES
        and left.entity_asset_key[1] not in EMPTY_VALUES
        and left.entity_asset_key == right.entity_asset_key
    ):
        return True
    if left.asset_code and left.asset_code == right.asset_code:
        left_time = (
            left.event.announcement_at.timestamp()
            if left.event.announcement_at is not None
            else left.event._utc_epoch()
        )
        right_time = (
            right.event.announcement_at.timestamp()
            if right.event.announcement_at is not None
            else right.event._utc_epoch()
        )
        if abs(left_time - right_time) <= 72 * 3600:
            return True
    if left.asset_code and right.asset_code and left.asset_code != right.asset_code:
        return False
    if (
        left.entity_asset_key[0] not in EMPTY_VALUES
        and left.entity_asset_key[0] == right.entity_asset_key[0]
        and left.deal_signatures
        and left.deal_signatures == right.deal_signatures
    ):
        left_time = (
            left.event.announcement_at.timestamp()
            if left.event.announcement_at is not None
            else left.event._utc_epoch()
        )
        right_time = (
            right.event.announcement_at.timestamp()
            if right.event.announcement_at is not None
            else right.event._utc_epoch()
        )
        return abs(left_time - right_time) <= 72 * 3600
    title_similarity = jaccard(left.title_tokens, right.title_tokens)
    if title_similarity >= 0.66:
        return True
    if (
        left.entity_asset_key[0] not in EMPTY_VALUES
        and left.entity_asset_key[0] == right.entity_asset_key[0]
        and title_similarity >= 0.42
    ):
        left_time = (
            left.event.announcement_at.timestamp()
            if left.event.announcement_at is not None
            else left.event._utc_epoch()
        )
        right_time = (
            right.event.announcement_at.timestamp()
            if right.event.announcement_at is not None
            else right.event._utc_epoch()
        )
        return abs(left_time - right_time) <= 72 * 3600
    return False


def _asset_code(value: str) -> str:
    normalized = normalize_text(value)
    patterns = [
        r"\b[a-z]{2,}[-‐–]?\d{2,}[a-z0-9-]*\b",
        r"\b[a-z]{2,}\d{2,}\b",
    ]
    for pattern in patterns:
        match = re.search(pattern, normalized)
        if match:
            return match.group(0).replace("‐", "-").replace("–", "-")
    return ""


def _deal_signatures(value: str) -> frozenset[str]:
    text = normalize_text(value)
    mapping = {
        "许可": ("许可", "license", "licence"),
        "收购": ("收购", "acquisition", "takeover"),
        "并购": ("并购", "合并", "merger"),
        "融资": ("融资", "financing", "subscription", "private placement"),
        "里程碑": ("里程碑", "milestone"),
        "合作": ("合作", "collaboration"),
        "期权": ("期权", "option"),
        "商业化": ("商业化", "commercialization"),
    }
    return frozenset(
        signature
        for signature, variants in mapping.items()
        if any(normalize_text(variant) in text for variant in variants)
    )


def _merge_cluster(cluster: list[_EventItem]) -> DealEvent:
    ordered = sorted(
        (item.event for item in cluster),
        key=lambda event: (
            event.status == "confirmed",
            event.score,
            len(event.evidence),
            event.announcement_at is not None,
        ),
        reverse=True,
    )
    base = DealEvent(**{**ordered[0].__dict__})
    base.event_id = min(event.event_id for event in ordered)
    base.source_urls = []
    base.source_kinds = []
    base.evidence = []
    base.score = max(event.score for event in ordered)
    base.status = "confirmed" if any(event.status == "confirmed" for event in ordered) else "reported"

    for event in ordered:
        _fill_empty(base, event)
        for url in event.source_urls:
            if url and url not in base.source_urls:
                base.source_urls.append(url)
        for kind in event.source_kinds:
            if kind and kind not in base.source_kinds:
                base.source_kinds.append(kind)
        existing_urls = {evidence.url for evidence in base.evidence}
        for evidence in event.evidence:
            if evidence.url not in existing_urls:
                base.evidence.append(evidence)
                existing_urls.add(evidence.url)

    base.evidence.sort(key=lambda evidence: evidence.published_at or evidence._utc_epoch(), reverse=True)
    return base


def _fill_empty(base: DealEvent, candidate: DealEvent) -> None:
    for field_name in (
        "licensor",
        "licensee",
        "transaction",
        "asset",
        "indication",
        "amount",
        "region_stage",
        "notes",
        "category",
    ):
        current = str(getattr(base, field_name) or "").strip()
        if current.lower() in EMPTY_VALUES:
            value = str(getattr(candidate, field_name) or "").strip()
            if value.lower() not in EMPTY_VALUES:
                setattr(base, field_name, value)
    if base.announcement_at is None and candidate.announcement_at is not None:
        base.announcement_at = candidate.announcement_at
