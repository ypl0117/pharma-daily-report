from datetime import date, datetime, timezone

from pharma_daily.timeutil import report_window


def test_report_window_is_24_hours_ending_at_local_cutoff():
    start, end = report_window(date(2026, 12, 25), "Asia/Shanghai", "07:50")
    assert start == datetime(2026, 12, 23, 23, 50, tzinfo=timezone.utc)
    assert end == datetime(2026, 12, 24, 23, 50, tzinfo=timezone.utc)
    assert (end - start).total_seconds() == 24 * 3600
