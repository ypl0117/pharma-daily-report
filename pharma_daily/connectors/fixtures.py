from __future__ import annotations

import json
import time
from datetime import datetime
from pathlib import Path

from pharma_daily.connectors.base import Connector, in_window
from pharma_daily.models import ConnectorResult, Document, SourceStatus


class FixtureConnector(Connector):
    name = "离线样例"
    kind = "fixture"

    def __init__(self, documents_path: Path) -> None:
        self.documents_path = documents_path

    def fetch(self, window_start: datetime, window_end: datetime) -> ConnectorResult:
        started = time.monotonic()
        try:
            raw = json.loads(self.documents_path.read_text(encoding="utf-8"))
            parsed = [Document.from_dict(item) for item in raw]
            documents = [
                document
                for document in parsed
                if in_window(document.published_at, window_start, window_end)
            ]
            return ConnectorResult(
                documents=documents,
                status=SourceStatus(
                    name=self.name,
                    kind=self.kind,
                    ok=True,
                    fetched=len(documents),
                    matched=len(documents),
                    requests=0,
                    duration_ms=int((time.monotonic() - started) * 1000),
                ),
            )
        except Exception as exc:  # noqa: BLE001 - source isolation boundary
            return ConnectorResult(
                status=SourceStatus(
                    name=self.name,
                    kind=self.kind,
                    ok=False,
                    error=str(exc),
                    duration_ms=int((time.monotonic() - started) * 1000),
                )
            )
