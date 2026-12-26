from datetime import datetime, timezone

import pytest

from pharma_daily.models import Report, SourceStatus
from pharma_daily.quality import (
    SourceAvailabilityError,
    assess_source_quality,
    require_publish_quality,
)


def _status(name: str, kind: str, ok: bool, requests: int = 1) -> SourceStatus:
    return SourceStatus(name=name, kind=kind, ok=ok, requests=requests)


def test_all_collection_sources_failed_is_a_publish_failure():
    quality = assess_source_quality(
        [
            _status("HKEX", "hkex", False),
            _status("CNINFO", "cninfo", False),
            _status("PR", "pr_newswire", False),
        ]
    )
    assert quality["status"] == "failed"
    with pytest.raises(SourceAvailabilityError):
        require_publish_quality(
            [
                _status("HKEX", "hkex", False),
                _status("CNINFO", "cninfo", False),
            ]
        )


def test_partial_collection_is_publishable_but_marked_partial():
    quality = assess_source_quality(
        [
            _status("HKEX", "hkex", True),
            _status("SEC", "sec", False),
            _status("AI", "ai_search", True, requests=0),
            _status("PDF", "pdf_enrich", False),
        ]
    )
    assert quality["status"] == "partial"
    assert quality["successful_sources"] == 1
    assert quality["failed_sources"] == 1


def test_fixture_is_a_valid_offline_source():
    quality = assess_source_quality(
        [_status("Fixture", "fixture", True, requests=0)]
    )
    assert quality["status"] == "ok"


def test_report_dataclass_can_serialize_quality_field():
    now = datetime(2026, 12, 26, tzinfo=timezone.utc)
    report = Report(
        report_date="2026-12-26",
        title="日报",
        window_start=now,
        window_end=now,
        generated_at=now,
        scope="范围",
        summary="摘要",
        kpis=[],
        events=[],
        references=[],
        source_status=[],
        rejected=[],
        quality={"status": "ok"},
    )
    assert report.to_dict()["quality"] == {"status": "ok"}
