from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import datetime

from pharma_daily.models import ConnectorResult, Document


class Connector(ABC):
    name: str
    kind: str

    @abstractmethod
    def fetch(self, window_start: datetime, window_end: datetime) -> ConnectorResult:
        raise NotImplementedError


def in_window(value: datetime | None, start: datetime, end: datetime) -> bool:
    return value is not None and start <= value <= end


def dedupe_documents(documents: list[Document]) -> list[Document]:
    result: list[Document] = []
    seen: set[str] = set()
    for document in documents:
        key = document.raw_id or document.url
        if key in seen:
            continue
        seen.add(key)
        result.append(document)
    return result
