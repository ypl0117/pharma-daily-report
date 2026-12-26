from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any


def iso_datetime(value: datetime | None) -> str | None:
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


@dataclass
class Document:
    source_name: str
    source_kind: str
    title: str
    url: str
    published_at: datetime | None
    fetched_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    summary: str = ""
    body: str = ""
    language: str = ""
    company: str = ""
    ticker: str = ""
    raw_id: str = ""
    hints: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["published_at"] = iso_datetime(self.published_at)
        data["fetched_at"] = iso_datetime(self.fetched_at)
        return data

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Document":
        values = dict(data)
        for key in ("published_at", "fetched_at"):
            raw = values.get(key)
            if isinstance(raw, str) and raw:
                values[key] = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        allowed = set(cls.__dataclass_fields__)
        return cls(**{key: value for key, value in values.items() if key in allowed})


@dataclass
class SourceStatus:
    name: str
    kind: str
    ok: bool
    fetched: int = 0
    matched: int = 0
    requests: int = 0
    duration_ms: int = 0
    error: str = ""
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ConnectorResult:
    documents: list[Document] = field(default_factory=list)
    status: SourceStatus | None = None


@dataclass
class Evidence:
    source_name: str
    url: str
    title: str
    quote: str
    published_at: datetime | None = None

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["published_at"] = iso_datetime(self.published_at)
        return data

    def _utc_epoch(self) -> float:
        value = self.published_at or datetime(1970, 1, 1, tzinfo=timezone.utc)
        return value.astimezone(timezone.utc).timestamp()


@dataclass
class DealEvent:
    event_id: str
    category: str
    announcement_at: datetime | None
    licensor: str
    licensee: str
    transaction: str
    asset: str
    indication: str
    amount: str
    region_stage: str
    notes: str
    status: str = "reported"
    score: int = 0
    source_urls: list[str] = field(default_factory=list)
    evidence: list[Evidence] = field(default_factory=list)
    source_kinds: list[str] = field(default_factory=list)
    reject_reason: str = ""

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["announcement_at"] = iso_datetime(self.announcement_at)
        data["evidence"] = [item.to_dict() for item in self.evidence]
        return data

    def _utc_epoch(self) -> float:
        value = self.announcement_at or datetime(1970, 1, 1, tzinfo=timezone.utc)
        return value.astimezone(timezone.utc).timestamp()


@dataclass
class RejectedDocument:
    title: str
    url: str
    source_name: str
    reason: str
    published_at: datetime | None

    def to_dict(self) -> dict[str, Any]:
        return {
            "title": self.title,
            "url": self.url,
            "source_name": self.source_name,
            "reason": self.reason,
            "published_at": iso_datetime(self.published_at),
        }


@dataclass
class Report:
    report_date: str
    title: str
    window_start: datetime
    window_end: datetime
    generated_at: datetime
    scope: str
    summary: str
    kpis: list[dict[str, Any]]
    events: list[DealEvent]
    references: list[Evidence]
    source_status: list[SourceStatus]
    rejected: list[RejectedDocument]
    notes: list[str] = field(default_factory=list)
    quality: dict[str, Any] = field(default_factory=dict)

    @property
    def all_sources_ok(self) -> bool:
        return all(item.ok for item in self.source_status)

    def to_dict(self) -> dict[str, Any]:
        return {
            "report_date": self.report_date,
            "title": self.title,
            "window_start": iso_datetime(self.window_start),
            "window_end": iso_datetime(self.window_end),
            "generated_at": iso_datetime(self.generated_at),
            "scope": self.scope,
            "summary": self.summary,
            "kpis": self.kpis,
            "events": [item.to_dict() for item in self.events],
            "references": [item.to_dict() for item in self.references],
            "source_status": [item.to_dict() for item in self.source_status],
            "rejected": [item.to_dict() for item in self.rejected],
            "notes": self.notes,
            "quality": self.quality,
            "all_sources_ok": self.all_sources_ok,
        }
