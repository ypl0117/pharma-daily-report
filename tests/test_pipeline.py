import json
from pathlib import Path

from pharma_daily.pipeline import run_pipeline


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
