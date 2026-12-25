from __future__ import annotations

import html
import re
import unicodedata
from collections import Counter


TAG_RE = re.compile(r"<[^>]+>")
SPACE_RE = re.compile(r"\s+")
URL_RE = re.compile(r"https?://[^\s<>\]\)\"']+")

TRADITIONAL_TO_SIMPLIFIED = str.maketrans(
    {
        "為": "为", "與": "与", "個": "个", "這": "这", "來": "来", "時": "时",
        "間": "间", "會": "会", "後": "后", "進": "进", "開": "开", "關": "关",
        "發": "发", "現": "现", "動": "动", "務": "务", "藥": "药", "醫": "医",
        "製": "制", "業": "业", "學": "学", "術": "术", "體": "体", "係": "系",
        "統": "统", "團": "团", "隊": "队", "長": "长", "門": "门", "價": "价",
        "錢": "钱", "億": "亿", "萬": "万", "資": "资", "產": "产", "權": "权",
        "證": "证", "書": "书", "報": "报", "訊": "讯", "網": "网", "頁": "页",
        "銀": "银", "東": "东", "廣": "广", "華": "华", "國": "国", "際": "际",
        "區": "区", "臺": "台", "灣": "湾", "韓": "韩", "歐": "欧", "亞": "亚",
        "陸": "陆", "復": "复", "許": "许", "諾": "诺", "協": "协", "議": "议",
        "約": "约", "獨": "独", "轉": "转", "讓": "让", "並": "并", "購": "购",
        "併": "并", "畢": "毕", "標": "标", "點": "点", "適": "适", "應": "应",
        "癥": "症", "腫": "肿", "療": "疗", "細": "细", "膠": "胶", "聯": "联",
        "連": "连", "續": "续", "訂": "订", "補": "补", "線": "线", "臨": "临",
        "牀": "床", "試": "试", "劑": "剂", "屬": "属", "優": "优", "觸": "触",
        "內": "内", "該": "该", "於": "于", "從": "从", "對": "对", "將": "将",
        "給": "给", "總": "总", "數": "数", "據": "据", "處": "处", "理": "理",
        "視": "视", "覺": "觉", "覺": "觉", "圖": "图", "機": "机", "構": "构",
        "貿": "贸", "運": "运", "輸": "输", "農": "农", "獸": "兽", "診": "诊",
        "斷": "断", "質": "质", "樣": "样", "園": "园", "區": "区", "載": "载",
        "變": "变", "更": "更", "稱": "称", "號": "号", "碼": "码", "錄": "录",
        "張": "张", "興": "兴", "濟": "济", "師": "师", "範": "范", "閣": "阁",
        "愛": "爱", "樂": "乐", "異": "异", "創": "创", "新": "新", "當": "当",
        "還": "还", "無": "无", "實": "实", "線": "线", "雙": "双", "單": "单",
    }
)


def clean_html(value: str | None) -> str:
    if not value:
        return ""
    text = html.unescape(value)
    text = TAG_RE.sub("", text)
    return SPACE_RE.sub(" ", text).strip()


def normalize_text(value: str) -> str:
    normalized = unicodedata.normalize("NFKC", value or "").translate(
        TRADITIONAL_TO_SIMPLIFIED
    ).lower()
    return SPACE_RE.sub(" ", normalized).strip()


def contains_any(text: str, terms: list[str]) -> list[str]:
    haystack = normalize_text(text)
    found: list[str] = []
    for term in terms:
        if normalize_text(term) in haystack:
            found.append(term)
    return found


def extract_urls(value: str) -> list[str]:
    urls: list[str] = []
    seen: set[str] = set()
    for match in URL_RE.findall(value or ""):
        cleaned = match.rstrip(".,;")
        if cleaned not in seen:
            seen.add(cleaned)
            urls.append(cleaned)
    return urls


def title_ngrams(value: str, size: int = 3) -> Counter[str]:
    normalized = re.sub(r"[^\w\u4e00-\u9fff]+", "", normalize_text(value))
    if len(normalized) < size:
        return Counter([normalized]) if normalized else Counter()
    return Counter(normalized[index : index + size] for index in range(len(normalized) - size + 1))


def jaccard(left: Counter[str], right: Counter[str]) -> float:
    if not left or not right:
        return 0.0
    keys = set(left) | set(right)
    numerator = sum(min(left[key], right[key]) for key in keys)
    denominator = sum(max(left[key], right[key]) for key in keys)
    return numerator / denominator if denominator else 0.0


def truncate(value: str, limit: int = 240) -> str:
    text = SPACE_RE.sub(" ", value or "").strip()
    if len(text) <= limit:
        return text
    return text[: limit - 1].rstrip() + "…"
