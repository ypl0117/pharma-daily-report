from datetime import datetime
from zoneinfo import ZoneInfo

from pharma_daily.scheduler import next_run_at, report_date_for_now


def test_next_run_at_uses_same_day_before_cutoff():
    now = datetime(2026, 12, 25, 6, 30, tzinfo=ZoneInfo("Asia/Shanghai"))
    target = next_run_at(now, "Asia/Shanghai", "07:50")
    assert target == datetime(2026, 12, 25, 7, 50, tzinfo=ZoneInfo("Asia/Shanghai"))


def test_next_run_at_rolls_to_next_day_after_cutoff():
    now = datetime(2026, 12, 25, 8, 0, tzinfo=ZoneInfo("Asia/Shanghai"))
    target = next_run_at(now, "Asia/Shanghai", "07:50")
    assert target == datetime(2026, 12, 26, 7, 50, tzinfo=ZoneInfo("Asia/Shanghai"))


def test_report_date_before_cutoff_uses_previous_complete_window():
    now = datetime(2026, 12, 25, 6, 30, tzinfo=ZoneInfo("Asia/Shanghai"))
    assert report_date_for_now(now, "Asia/Shanghai", "07:50") == "2026-12-24"


def test_report_date_after_cutoff_uses_current_date():
    now = datetime(2026, 12, 25, 7, 51, tzinfo=ZoneInfo("Asia/Shanghai"))
    assert report_date_for_now(now, "Asia/Shanghai", "07:50") == "2026-12-25"
