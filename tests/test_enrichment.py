from pharma_daily.enrichment import extract_hints


def test_extract_hints_from_milestone_announcement():
    hints = extract_hints(
        "自願公告 觸發向優時比(UCB)收取2,000萬美元的ATG-201近期里程碑付款",
        "德琪醫藥",
        "ATG-201為CD19×CD3 T細胞銜接器抗體，用於治療B細胞介導的自身免疫性疾病。"
        "根據全球獨家許可協議，本集團將收取2,000萬美元近期里程碑付款。",
    )
    assert hints["asset"] == "ATG-201"
    assert hints["licensee"] == "優時比(UCB)"
    assert "2,000萬美元" in hints["amount"]
    assert hints["indication"] == "B細胞介導的自身免疫性疾病"
    assert "全球" in hints["region_stage"]


def test_extract_hints_from_chinese_license_announcement():
    hints = extract_hints(
        "关于与广州医药集团有限公司全资子公司签署《许可、开发与商业化协议》的公告",
        "复旦张江",
        "公司与广州医药集团有限公司全资子公司签署许可协议。标的为抗DLL3抗体偶联药物BB05，"
        "项目处于I期，用于治疗小细胞肺癌，首付款人民币1.2亿元，研发里程碑预计人民币4.1亿元。",
    )
    assert hints["asset"] == "BB05"
    assert "广州医药集团" in hints["licensee"]
    assert "1.2亿元" in hints["amount"]
    assert "4.1亿元" in hints["amount"]
    assert hints["indication"] == "小细胞肺癌"
    assert "I期" in hints["region_stage"]
