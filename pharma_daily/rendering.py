from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from jinja2 import Environment, FileSystemLoader, select_autoescape

from pharma_daily.models import Report
from pharma_daily.text import truncate
from pharma_daily.timeutil import display_time, display_window


class ReportRenderer:
    def __init__(self, output_dir: Path, timezone_name: str = "Asia/Shanghai") -> None:
        self.output_dir = output_dir
        self.timezone_name = timezone_name
        template_dir = Path(__file__).parent / "templates"
        self.environment = Environment(
            loader=FileSystemLoader(str(template_dir)),
            autoescape=select_autoescape(["html", "xml"]),
            trim_blocks=True,
            lstrip_blocks=True,
        )
        self.environment.filters["display_time"] = self._display_time
        self.environment.filters["short_text"] = truncate

    def _display_time(self, value: Any) -> str:
        if not value:
            return "时间未知"
        if isinstance(value, str):
            from datetime import datetime

            value = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return display_time(value, self.timezone_name)

    def render_report(self, report: Report) -> dict[str, Path]:
        date_dir = self.output_dir / report.report_date
        date_dir.mkdir(parents=True, exist_ok=True)
        report_json_path = date_dir / "report.json"
        report_json_path.write_text(
            json.dumps(report.to_dict(), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

        report_data = report.to_dict()
        ref_map = {
            reference["url"]: index
            for index, reference in enumerate(report_data["references"], start=1)
        }
        events_view = []
        for event in report_data["events"]:
            item = dict(event)
            item["reference_indices"] = sorted(
                {
                    ref_map[evidence["url"]]
                    for evidence in event.get("evidence", [])
                    if evidence.get("url") in ref_map
                }
            )
            events_view.append(item)

        context = {
            "report": report_data,
            "events": events_view,
            "window_display": display_window(
                report.window_start,
                report.window_end,
                self.timezone_name,
            ),
            "generated_display": display_time(report.generated_at, self.timezone_name),
            "ok_source_count": sum(1 for item in report.source_status if item.ok),
            "failed_source_count": sum(1 for item in report.source_status if not item.ok),
        }
        template = self.environment.get_template("report.html.j2")
        output_html = template.render(**context, index_href="../index.html")
        named_path = date_dir / f"医药交易日报-{report.report_date.replace('-', '')}.html"
        named_path.write_text(output_html, encoding="utf-8")
        latest_path = self.refresh_latest()
        self.render_index()
        return {
            "report_json": report_json_path,
            "report_html": named_path,
            "latest_html": latest_path,
            "index_html": self.output_dir / "index.html",
        }

    def refresh_latest(self) -> Path:
        candidates: list[tuple[str, Path]] = []
        for report_json in self.output_dir.glob("*/report.json"):
            try:
                data = json.loads(report_json.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            report_date = str(data.get("report_date", ""))
            date_dir = report_json.parent
            html_path = date_dir / f"医药交易日报-{report_date.replace('-', '')}.html"
            if report_date and html_path.exists():
                candidates.append((report_date, html_path))
        latest_path = self.output_dir / "latest.html"
        if not candidates:
            return latest_path
        _, newest_html = max(candidates, key=lambda item: item[0])
        content = newest_html.read_text(encoding="utf-8").replace(
            'href="../index.html"',
            'href="index.html"',
        )
        latest_path.write_text(content, encoding="utf-8")
        return latest_path

    def render_index(self) -> Path:
        self.output_dir.mkdir(parents=True, exist_ok=True)
        reports: list[dict[str, Any]] = []
        report_files = sorted(self.output_dir.glob("*/report.json"), reverse=True)
        for report_json in report_files:
            try:
                data = json.loads(report_json.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            reports.append(
                {
                    "report_date": data.get("report_date", ""),
                    "summary": data.get("summary", ""),
                    "event_count": len(data.get("events", [])),
                    "failed_sources": sum(
                        1 for item in data.get("source_status", []) if not item.get("ok")
                    ),
                    "path": f"{report_json.parent.name}/医药交易日报-{report_json.parent.name.replace('-', '')}.html",
                }
            )
        html = self.environment.get_template("index.html.j2").render(reports=reports)
        index_path = self.output_dir / "index.html"
        index_path.write_text(html, encoding="utf-8")
        return index_path


def public_url_for(report_date: str) -> str:
    base = os.environ.get("PUBLIC_REPORT_BASE_URL", "").rstrip("/")
    if not base:
        return ""
    filename = f"医药交易日报-{report_date.replace('-', '')}.html"
    return f"{base}/{report_date}/{filename}"
