from datetime import datetime, timezone

from pharma_daily.analysis.dedupe import cluster_events
from pharma_daily.models import DealEvent, Evidence


def _event(identifier: str, title: str, status: str, score: int) -> DealEvent:
    evidence = Evidence(
        source_name="source",
        url=f"https://example.com/{identifier}",
        title=title,
        quote=title,
        published_at=datetime(2026, 12, 24, tzinfo=timezone.utc),
    )
    return DealEvent(
        event_id=identifier,
        category="国内交易",
        announcement_at=datetime(2026, 12, 24, tzinfo=timezone.utc),
        licensor="德琪医药有限公司",
        licensee="UCB",
        transaction=title,
        asset="ATG-201",
        indication="自身免疫性疾病",
        amount="US$20 million",
        region_stage="全球",
        notes="",
        status=status,
        score=score,
        source_urls=[evidence.url],
        evidence=[evidence],
        source_kinds=["hkex" if status == "confirmed" else "pr_newswire"],
    )


def test_duplicate_events_merge_and_keep_primary_status():
    left = _event("a", "德琪医药 ATG-201 全球许可协议里程碑付款", "confirmed", 20)
    right = _event("b", "德琪医药触发 ATG-201 全球许可协议里程碑付款", "reported", 10)
    merged = cluster_events([right, left])
    assert len(merged) == 1
    assert merged[0].status == "confirmed"
    assert len(merged[0].evidence) == 2


def test_traditional_and_simplified_disclosures_merge_for_same_licensor():
    left = _event("a", "復旦張江與廣藥集團訂立許可、開發與商業化協議", "confirmed", 20)
    right = _event("b", "复旦张江与广州医药集团签署许可开发和商业化协议", "confirmed", 20)
    left.licensor = "復旦張江"
    right.licensor = "复旦张江"
    left.asset = "待核验"
    right.asset = "待核验"
    merged = cluster_events([left, right])
    assert len(merged) == 1
    assert len(merged[0].evidence) == 2
