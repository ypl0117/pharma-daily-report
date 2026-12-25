from datetime import datetime, timezone

from pharma_daily.analysis.rules import evaluate_document, extract_amount
from pharma_daily.config import load_config
from pharma_daily.models import Document


def _base_document(title: str, summary: str, kind: str = "hkex") -> Document:
    return Document(
        source_name="test",
        source_kind=kind,
        title=title,
        url="https://example.com/item",
        published_at=datetime(2026, 12, 24, tzinfo=timezone.utc),
        summary=summary,
    )


def test_therapeutic_license_is_included():
    config = load_config("config/settings.json")
    document = _base_document(
        "某公司签署抗体偶联药物全球许可协议",
        "授予合作方用于肿瘤治疗的 ADC 药物权益，首付 US$20 million。",
    )
    result = evaluate_document(document, config["filters"])
    assert result.relevant
    assert result.event is not None
    assert result.event.category == "国内交易"
    assert result.event.status == "confirmed"


def test_medical_device_and_ivd_are_excluded():
    config = load_config("config/settings.json")
    document = _base_document(
        "某公司收购医疗器械和 IVD 体外诊断资产",
        "交易标的为 medical device 与诊断试剂。",
    )
    result = evaluate_document(document, config["filters"])
    assert not result.relevant
    assert result.rejected is not None
    assert "排除范围" in result.reason


def test_generic_pharma_collaboration_without_asset_is_excluded():
    config = load_config("config/settings.json")
    document = _base_document(
        "恩威医药关于与九州通医药集团签署战略合作协议的公告",
        "双方就医药商业配送渠道建立战略合作。",
        kind="cninfo",
    )
    result = evaluate_document(document, config["filters"])
    assert not result.relevant
    assert result.rejected is not None


def test_amount_extraction_keeps_currency_units():
    value = extract_amount("首付 US$20 million，另付 RMB 1.2 亿元里程碑。")
    assert "US$20 million" in value
    assert "RMB 1.2 亿元" in value
