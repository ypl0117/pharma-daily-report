from __future__ import annotations

import logging
import time as time_module
from datetime import datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from pharma_daily.config import load_config
from pharma_daily.pipeline import run_pipeline


LOGGER = logging.getLogger("pharma_daily.scheduler")


def next_run_at(
    now: datetime,
    timezone_name: str,
    cutoff_time: str,
) -> datetime:
    zone = ZoneInfo(timezone_name)
    hour, minute = (int(part) for part in cutoff_time.split(":", 1))
    local_now = now.astimezone(zone)
    target = datetime.combine(local_now.date(), time(hour, minute), tzinfo=zone)
    if target <= local_now:
        target += timedelta(days=1)
    return target


def report_date_for_now(
    now: datetime,
    timezone_name: str,
    cutoff_time: str,
) -> str:
    zone = ZoneInfo(timezone_name)
    hour, minute = (int(part) for part in cutoff_time.split(":", 1))
    local_now = now.astimezone(zone)
    cutoff = datetime.combine(local_now.date(), time(hour, minute), tzinfo=zone)
    report_date = local_now.date() if local_now >= cutoff else local_now.date() - timedelta(days=1)
    return report_date.isoformat()


def run_daemon(
    *,
    config_path: str | Path | None = None,
    run_immediately: bool = False,
) -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    while True:
        config = load_config(config_path)
        report_config = config["report"]
        timezone_name = report_config["timezone"]
        cutoff_time = report_config["cutoff_time"]

        if run_immediately:
            _run_once(config_path, timezone_name, cutoff_time)
            run_immediately = False

        target = next_run_at(datetime.now(ZoneInfo(timezone_name)), timezone_name, cutoff_time)
        LOGGER.info("Next report run: %s", target.isoformat())
        while True:
            remaining = (target - datetime.now(ZoneInfo(timezone_name))).total_seconds()
            if remaining <= 0:
                break
            time_module.sleep(min(remaining, 60))
        _run_once(config_path, timezone_name, cutoff_time)


def _run_once(
    config_path: str | Path | None,
    timezone_name: str,
    cutoff_time: str,
) -> None:
    now = datetime.now(ZoneInfo(timezone_name))
    report_date = report_date_for_now(now, timezone_name, cutoff_time)
    for attempt in range(3):
        try:
            result = run_pipeline(
                report_date_value=report_date,
                config_path=config_path,
            )
            LOGGER.info(
                "Report generated: %s, events=%s, failures=%s, html=%s",
                result.report_date,
                result.event_count,
                result.source_failures,
                result.report_html,
            )
            return
        except Exception:  # noqa: BLE001 - daemon must keep running
            LOGGER.exception("Report run failed, attempt %s/3", attempt + 1)
            if attempt < 2:
                time_module.sleep(60 * (2**attempt))
    LOGGER.error("Report for %s was not generated after three attempts", report_date)
