from __future__ import annotations

import io
import re
import time
from typing import Any

from pharma_daily.analysis.rules import evaluate_document, extract_amount
from pharma_daily.http import HttpClient
from pharma_daily.models import Document, SourceStatus
from pharma_daily.text import normalize_text, truncate


ASSET_CODE_RE = re.compile(
    r"(?<![A-Za-z0-9])[A-Z]{2,10}-\d{2,}[A-Za-z0-9-]*(?![A-Za-z0-9])"
)
ATTACHED_ASSET_CODE_RE = re.compile(
    r"(?<![A-Za-z0-9])[A-Z]{2,10}\d{2,}(?![A-Za-z0-9])"
)
TARGET_PREFIXES = (
    "CD",
    "HER",
    "PD",
    "IL",
    "DLL",
    "B7",
    "BCMA",
    "EGFR",
    "KRAS",
    "CLDN",
    "TROP",
)
INDICATION_TERMS = (
    "小细胞肺癌",
    "非小细胞肺癌",
    "肺癌",
    "乳腺癌",
    "胃癌",
    "肝癌",
    "结直肠癌",
    "实体瘤",
    "多发性骨髓瘤",
    "淋巴瘤",
    "白血病",
    "自身免疫性疾病",
    "类风湿关节炎",
    "银屑病",
    "炎症性肠病",
    "罕见病",
    "肥胖",
    "糖尿病",
)


def enrich_pdf_documents(
    documents: list[Document],
    config: dict[str, Any],
    client: HttpClient,
    max_documents: int = 12,
) -> SourceStatus:
    started = time.monotonic()
    candidates = [
        document
        for document in documents
        if document.source_kind in {"hkex", "cninfo"}
        and document.url.lower().split("?", 1)[0].endswith(".pdf")
        and evaluate_document(document, config["filters"]).relevant
    ][:max_documents]
    if not candidates:
        return SourceStatus(
            name="PDF 正文抽取",
            kind="pdf_enrich",
            ok=True,
            notes=["未发现需要抽取的候选 PDF"],
            duration_ms=int((time.monotonic() - started) * 1000),
        )

    try:
        from pypdf import PdfReader
    except ImportError:
        return SourceStatus(
            name="PDF 正文抽取",
            kind="pdf_enrich",
            ok=False,
            error="未安装 pypdf，无法读取一手公告 PDF",
            duration_ms=int((time.monotonic() - started) * 1000),
        )

    errors: list[str] = []
    enriched = 0
    requests = 0
    for document in candidates:
        requests += 1
        try:
            response = client.get(document.url)
            reader = PdfReader(io.BytesIO(response.body))
            page_texts: list[str] = []
            for page in reader.pages[:6]:
                try:
                    page_texts.append(page.extract_text() or "")
                except Exception as exc:  # noqa: BLE001 - keep other pages usable
                    errors.append(f"{document.raw_id or document.url}: {exc}")
            body = "\n".join(page_texts).strip()
            if not body:
                continue
            document.body = body[:30000]
            hints = extract_hints(document.title, document.company, body)
            for key, value in hints.items():
                if value and not document.hints.get(key):
                    document.hints[key] = value
            enriched += 1
        except Exception as exc:  # noqa: BLE001 - source/parser isolation
            errors.append(f"{document.raw_id or document.url}: {exc}")

    return SourceStatus(
        name="PDF 正文抽取",
        kind="pdf_enrich",
        ok=enriched > 0 or not candidates,
        fetched=len(candidates),
        matched=enriched,
        requests=requests,
        error="; ".join(errors)[:500],
        notes=["仅用于已经命中交易关键词的一手公告 PDF；最多读取前 6 页"],
        duration_ms=int((time.monotonic() - started) * 1000),
    )


def extract_hints(title: str, company: str, body: str) -> dict[str, str]:
    combined = f"{title}\n{body}"
    compact_body = body[:9000]
    hints: dict[str, str] = {}

    asset = _extract_asset(combined)
    if asset:
        hints["asset"] = asset

    licensee = _extract_counterparty(title)
    if licensee:
        hints["licensee"] = licensee

    amount = _extract_transaction_amount(f"{title}\n{compact_body}")
    if amount:
        hints["amount"] = amount

    indication = _extract_indication(compact_body, asset)
    if indication:
        hints["indication"] = indication

    region_stage = _extract_region_stage(compact_body, asset)
    if region_stage:
        hints["region_stage"] = region_stage

    quote = _extract_evidence_quote(body, asset)
    if quote:
        hints["evidence_quote"] = quote

    if company and not hints.get("licensor"):
        hints["licensor"] = company
    return hints


def _extract_asset(text: str) -> str:
    hyphenated = ASSET_CODE_RE.findall(text)
    if hyphenated:
        return hyphenated[0]
    for code in ATTACHED_ASSET_CODE_RE.findall(text):
        if not code.upper().startswith(TARGET_PREFIXES):
            return code
    return ""


def _extract_counterparty(title: str) -> str:
    patterns = [
        r"关于与(.{2,60}?)(?:签署|订立|签订)",
        r"关于與(.{2,60}?)(?:簽署|訂立|簽訂)",
        r"与(.{2,60}?)(?:签署|订立|签订)",
        r"與(.{2,60}?)(?:簽署|訂立|簽訂)",
        r"向(.{2,45}?)(?:收取|支付)",
        r"(?:被许可方|被授權方|licensee)[：:\s]+([^\n，。]{2,60})",
    ]
    for pattern in patterns:
        match = re.search(pattern, title, flags=re.IGNORECASE)
        if match:
            return match.group(1).strip(" ：:，。")
    return ""


def _extract_transaction_amount(text: str) -> str:
    collapsed = re.sub(r"\s+", "", text)
    chunks = re.split(r"[。；;]", collapsed)
    parts: list[str] = []
    labels = (
        (("首付", "首期", "upfront", "firstpayment"), "首付"),
        (("里程碑", "milestone"), "里程碑"),
        (("總額", "总额", "總代價", "总代价", "payment", "付款"), "付款"),
    )
    for chunk in chunks:
        if not any(term in chunk.lower() for group, _ in labels for term in group):
            continue
        amount = extract_amount(chunk)
        if not amount:
            continue
        label = next(
            (
                display
                for terms, display in labels
                if any(term in chunk.lower() for term in terms)
            ),
            "",
        )
        for part in amount.split("；"):
            value = f"{label}：{part}" if label else part
            if value not in parts:
                parts.append(value)
    if parts:
        return "；".join(parts[:4])
    return extract_amount(collapsed[:5000])


def _extract_indication(text: str, asset: str) -> str:
    context = _asset_context(text, asset) or text
    patterns = [
        r"用于治疗([^，,。；;\n]{2,90})",
        r"用于([^，,。；;\n]{2,90})",
        r"用於治療([^，,。；;\n]{2,90})",
        r"用於([^，,。；;\n]{2,90})",
        r"适应症(?:为|是|包括)?[：:\s]*([^，,。；;\n]{2,90})",
        r"適應症(?:為|是|包括)?[：:\s]*([^，,。；;\n]{2,90})",
        r"indicated for ([^.;\n]{2,90})",
    ]
    for pattern in patterns:
        match = re.search(pattern, context, flags=re.IGNORECASE)
        if match:
            candidate = truncate(match.group(1).strip(), 100)
            if not any(
                term in candidate
                for term in ("开发、注册", "首付", "里程碑", "商业化等权", "之权利")
            ):
                return candidate
    for term in INDICATION_TERMS:
        if term in context:
            return term
    for term in INDICATION_TERMS:
        if term in text:
            return term
    return ""


def _extract_region_stage(text: str, asset: str) -> str:
    wide_context = _asset_context(text, asset, radius=500) or text[:2500]
    near_context = _asset_context(text, asset, radius=180) or wide_context
    region = ""
    stage = ""
    for term in (
        "中国大陆",
        "中国内地",
        "中国",
        "中國",
        "大中华",
        "全球",
        "Mainland China",
        "Greater China",
        "global",
    ):
        if normalize_text(term) in normalize_text(wide_context):
            region = term
            break
    stage_pattern = r"(临床前|I\s*期|II\s*期|III\s*期|Phase\s*(?:I|II|III|1|2|3))"
    stage_match = re.search(stage_pattern, near_context, flags=re.IGNORECASE)
    if not stage_match:
        stage_match = re.search(stage_pattern, wide_context, flags=re.IGNORECASE)
    if stage_match:
        stage = re.sub(r"\s+", " ", stage_match.group(1)).strip()
    return " / ".join(item for item in (region, stage) if item)


def _extract_evidence_quote(body: str, asset: str) -> str:
    chunks = re.split(r"[。\n]", body)
    terms = [asset, "许可", "授權", "里程碑", "milestone", "license"]
    for chunk in chunks:
        value = chunk.strip()
        if 16 <= len(value) <= 360 and any(
            term and term.lower() in value.lower() for term in terms
        ):
            return truncate(value, 300)
    return truncate(body, 300)


def _asset_context(text: str, asset: str, radius: int = 500) -> str:
    if not asset:
        return ""
    chunks: list[str] = []
    start = 0
    while True:
        index = text.find(asset, start)
        if index < 0:
            break
        chunk = text[max(0, index - radius) : index + len(asset) + radius]
        if chunk not in chunks:
            chunks.append(chunk)
        start = index + len(asset)
        if len(chunks) >= 4:
            break
    return "\n".join(chunks)
