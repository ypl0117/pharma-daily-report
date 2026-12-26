import json

from pharma_daily.trigger import published_report_matches, trigger_workflow


def test_published_report_matches_requires_same_date_and_publishable_quality():
    report = {
        "report_date": "2026-12-26",
        "quality": {"status": "ok"},
        "source_status": [],
    }
    assert published_report_matches(report, "2026-12-26")
    assert not published_report_matches(report, "2026-12-25")
    report["quality"]["status"] = "failed"
    assert not published_report_matches(report, "2026-12-26")


def test_published_report_matches_derives_quality_for_legacy_reports():
    legacy = {
        "report_date": "2026-12-26",
        "source_status": [
            {
                "name": "HKEX",
                "kind": "hkex",
                "ok": True,
                "requests": 1,
            }
        ],
    }
    assert published_report_matches(legacy, "2026-12-26")


def test_published_report_matches_rejects_all_failed_sources():
    failed = {
        "report_date": "2026-12-26",
        "source_status": [
            {
                "name": "HKEX",
                "kind": "hkex",
                "ok": False,
                "requests": 1,
            }
        ],
    }
    assert not published_report_matches(failed, "2026-12-26")


def test_trigger_workflow_sends_workflow_dispatch_payload():
    captured = {}

    class Response:
        status = 204

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, traceback):
            return False

    def opener(request, timeout):
        captured["url"] = request.full_url
        captured["method"] = request.get_method()
        captured["authorization"] = request.get_header("Authorization")
        captured["payload"] = json.loads(request.data.decode("utf-8"))
        captured["timeout"] = timeout
        return Response()

    trigger_workflow(
        "owner/repo",
        "secret-token",
        report_date="2026-12-26",
        opener=opener,
    )
    assert captured["url"].endswith(
        "/repos/owner/repo/actions/workflows/daily.yml/dispatches"
    )
    assert captured["method"] == "POST"
    assert captured["authorization"] == "Bearer secret-token"
    assert captured["payload"] == {
        "ref": "main",
        "inputs": {"report_date": "2026-12-26"},
    }
