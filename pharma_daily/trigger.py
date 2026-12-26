from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from typing import Any

from pharma_daily.quality import assess_source_quality


class GitHubTriggerError(RuntimeError):
    pass


def published_report_matches(data: dict[str, Any], report_date: str) -> bool:
    if str(data.get("report_date", "")) != report_date:
        return False
    quality = data.get("quality") or assess_source_quality(
        data.get("source_status") or []
    )
    return quality.get("status") in {"ok", "partial"}


def report_is_published(
    public_base_url: str,
    report_date: str,
    *,
    timeout: int = 20,
    opener: Any = urllib.request.urlopen,
) -> bool:
    base = public_base_url.rstrip("/")
    url = f"{base}/{report_date}/report.json?check={int(time.time())}"
    request = urllib.request.Request(
        url,
        headers={
            "Accept": "application/json",
            "User-Agent": "YPL0117 PharmaDailyReport/0.1",
        },
    )
    try:
        with opener(request, timeout=timeout) as response:
            data = json.loads(response.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, OSError, ValueError):
        return False
    return published_report_matches(data, report_date)


def trigger_workflow(
    repository: str,
    token: str,
    *,
    workflow: str = "daily.yml",
    ref: str = "main",
    report_date: str = "",
    timeout: int = 30,
    opener: Any = urllib.request.urlopen,
) -> None:
    url = (
        f"https://api.github.com/repos/{repository}/actions/workflows/"
        f"{workflow}/dispatches"
    )
    inputs = {"report_date": report_date}
    body = json.dumps({"ref": ref, "inputs": inputs}).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=body,
        method="POST",
        headers={
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": "YPL0117 PharmaDailyReport/0.1",
            "X-GitHub-Api-Version": "2022-11-28",
        },
    )
    try:
        with opener(request, timeout=timeout) as response:
            if getattr(response, "status", 204) != 204:
                raise GitHubTriggerError(f"GitHub 返回了意外状态码 {response.status}")
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:500]
        raise GitHubTriggerError(
            f"触发 GitHub Actions 失败：HTTP {exc.code} {detail}"
        ) from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise GitHubTriggerError(f"触发 GitHub Actions 失败：{exc}") from exc
