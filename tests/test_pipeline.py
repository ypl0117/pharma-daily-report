import json
import shutil
from pathlib import Path

import pytest

from pharma_daily.connectors.base import Connector
from pharma_daily.models import ConnectorResult, SourceStatus
from pharma_daily.pipeline import run_pipeline
from pharma_daily.quality import SourceAvailabilityError


def test_offline_pipeline_renders_report_and_merges_sources(tmp_path, monkeypatch):
    monkeypatch.setenv("PHARMA_DAILY_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("PHARMA_DAILY_OUTPUT_DIR", str(tmp_path / "output"))
    monkeypatch.setenv("PHARMA_DAILY_CACHE_DIR", str(tmp_path / "cache"))
    result = run_pipeline(
        report_date_value="2026-12-25",
        offline=True,
        fixture_path="tests/fixtures/documents.json",
        skip_notify=True,
    )
    assert result.event_count == 2
    assert result.source_failures == 0
    assert result.report_html.exists()
    assert result.latest_html.exists()
    assert result.index_html.exists()
    assert 'href="../index.html"' in result.report_html.read_text(encoding="utf-8")
    assert 'href="index.html"' in result.latest_html.read_text(encoding="utf-8")

    report = json.loads(result.report_json.read_text(encoding="utf-8"))
    assert len(report["events"]) == 2
    assert any(len(event["evidence"]) == 2 for event in report["events"])
    html = result.report_html.read_text(encoding="utf-8")
    assert "德琪医药" in html
    assert "BB05" in html
    assert "http" in html

    second = run_pipeline(
        report_date_value="2026-12-25",
        offline=True,
        fixture_path="tests/fixtures/documents.json",
        skip_notify=True,
    )
    second_report = json.loads(second.report_json.read_text(encoding="utf-8"))
    assert [event["event_id"] for event in report["events"]] == [
        event["event_id"] for event in second_report["events"]
    ]
    assert [event["source_urls"] for event in report["events"]] == [
        event["source_urls"] for event in second_report["events"]
    ]


def test_report_validation_rejects_event_without_evidence():
    from pharma_daily.validation import validate_report_data

    errors = validate_report_data(
        {
            "report_date": "2026-12-25",
            "title": "日报",
            "summary": "摘要",
            "scope": "范围",
            "references": [],
            "source_status": [],
            "events": [
                {
                    "category": "国内交易",
                    "transaction": "许可",
                    "status": "confirmed",
                    "evidence": [],
                }
            ],
        }
    )
    assert any("没有证据" in error for error in errors)


def test_two_days_in_restored_site_keep_both_archives_and_newest_latest(
    tmp_path,
    monkeypatch,
):
    output_dir = tmp_path / "output"
    monkeypatch.setenv("PHARMA_DAILY_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("PHARMA_DAILY_OUTPUT_DIR", str(output_dir))
    monkeypatch.setenv("PHARMA_DAILY_CACHE_DIR", str(tmp_path / "cache"))

    run_pipeline(
        report_date_value="2026-12-25",
        offline=True,
        fixture_path="tests/fixtures/documents.json",
        skip_notify=True,
    )

    persisted_site = tmp_path / "persisted-site"
    shutil.copytree(output_dir, persisted_site)
    shutil.rmtree(output_dir)
    shutil.copytree(persisted_site, output_dir)

    second_fixture = tmp_path / "documents-2026-12-26.json"
    payload = json.loads(Path("tests/fixtures/documents.json").read_text(encoding="utf-8"))
    for item in payload:
        item["published_at"] = item["published_at"].replace("2026-12-24", "2026-12-25")
    second_fixture.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")

    run_pipeline(
        report_date_value="2026-12-26",
        offline=True,
        fixture_path=second_fixture,
        skip_notify=True,
    )
    assert (output_dir / "2026-12-25" / "report.json").exists()
    assert (output_dir / "2026-12-26" / "report.json").exists()
    index = (output_dir / "index.html").read_text(encoding="utf-8")
    assert "2026-12-25/医药交易日报-20261225.html" in index
    assert "2026-12-26/医药交易日报-20261226.html" in index
    assert "<title>医药交易日报-20261226</title>" in (
        output_dir / "latest.html"
    ).read_text(encoding="utf-8")

    run_pipeline(
        report_date_value="2026-12-25",
        offline=True,
        fixture_path="tests/fixtures/documents.json",
        skip_notify=True,
    )
    assert "<title>医药交易日报-20261226</title>" in (
        output_dir / "latest.html"
    ).read_text(encoding="utf-8")


class _FailedConnector(Connector):
    name = "失败来源"
    kind = "hkex"

    def fetch(self, window_start, window_end):
        return ConnectorResult(
            status=SourceStatus(
                name=self.name,
                kind=self.kind,
                ok=False,
                requests=1,
                error="simulated failure",
            )
        )


def test_all_sources_failed_does_not_overwrite_existing_output(
    tmp_path,
    monkeypatch,
):
    output_dir = tmp_path / "output"
    existing = output_dir / "2026-12-25"
    existing.mkdir(parents=True)
    previous_report = existing / "report.json"
    previous_report.write_text('{"stable": true}', encoding="utf-8")
    previous_latest = output_dir / "latest.html"
    previous_latest.write_text("stable latest", encoding="utf-8")

    monkeypatch.setenv("PHARMA_DAILY_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("PHARMA_DAILY_OUTPUT_DIR", str(output_dir))
    monkeypatch.setenv("PHARMA_DAILY_CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.setattr(
        "pharma_daily.pipeline._build_connectors",
        lambda config, client: [_FailedConnector()],
    )

    with pytest.raises(SourceAvailabilityError):
        run_pipeline(
            report_date_value="2026-12-25",
            skip_ai=True,
            skip_notify=True,
        )
    assert previous_report.read_text(encoding="utf-8") == '{"stable": true}'
    assert previous_latest.read_text(encoding="utf-8") == "stable latest"
    quality_path = tmp_path / "data" / "runs" / "2026-12-25" / "source-status.json"
    assert quality_path.exists()
