from __future__ import annotations

import time
import xml.etree.ElementTree as ET
from datetime import datetime
from urllib.parse import quote_plus

from pharma_daily.connectors.base import Connector, dedupe_documents, in_window
from pharma_daily.http import HttpClient, decode_body
from pharma_daily.models import ConnectorResult, Document, SourceStatus
from pharma_daily.text import clean_html, contains_any
from pharma_daily.timeutil import parse_rfc822


def _child_text(item: ET.Element, names: tuple[str, ...]) -> str:
    for name in names:
        element = item.find(name)
        if element is not None and element.text:
            return element.text.strip()
    return ""


def _parse_rss(
    xml_text: str,
    *,
    source_name: str,
    source_kind: str,
    window_start: datetime,
    window_end: datetime,
) -> list[Document]:
    root = ET.fromstring(xml_text)
    items = root.findall("./channel/item")
    documents: list[Document] = []

    for item in items:
        title = clean_html(_child_text(item, ("title",)))
        link = _child_text(item, ("link",))
        if not title or not link:
            continue
        published_at = parse_rfc822(_child_text(item, ("pubDate",)))
        if not in_window(published_at, window_start, window_end):
            continue
        description = clean_html(_child_text(item, ("description",)))
        source_element = item.find("source")
        publisher = ""
        publisher_url = ""
        if source_element is not None:
            publisher = clean_html(source_element.text)
            publisher_url = source_element.attrib.get("url", "")
        document = Document(
            source_name=publisher or source_name,
            source_kind=source_kind,
            title=title,
            url=link,
            published_at=published_at,
            summary=description,
            language=_guess_language(title + " " + description),
            raw_id=_child_text(item, ("guid",)),
            hints={"publisher_url": publisher_url},
        )
        documents.append(document)
    return documents


def _guess_language(value: str) -> str:
    return "zh" if any("\u4e00" <= char <= "\u9fff" for char in value) else "en"


class PRNewswireConnector(Connector):
    name = "PR Newswire"
    kind = "pr_newswire"

    def __init__(self, client: HttpClient, source_config: dict, filter_config: dict) -> None:
        self.client = client
        self.config = source_config
        self.filter_terms = (
            filter_config.get("deal_terms", []) + filter_config.get("asset_terms", [])
        )

    def fetch(self, window_start: datetime, window_end: datetime) -> ConnectorResult:
        started = time.monotonic()
        try:
            response = self.client.get(self.config["feed_url"])
            text = decode_body(response, fallback="utf-8")
            documents = _parse_rss(
                text,
                source_name=self.name,
                source_kind=self.kind,
                window_start=window_start,
                window_end=window_end,
            )
            documents = documents[: int(self.config.get("max_items", 300))]
            matched = [
                document
                for document in documents
                if contains_any(f"{document.title} {document.summary}", self.filter_terms)
            ]
            status = SourceStatus(
                name=self.name,
                kind=self.kind,
                ok=True,
                fetched=len(documents),
                matched=len(matched),
                requests=1,
                duration_ms=int((time.monotonic() - started) * 1000),
            )
            return ConnectorResult(documents=dedupe_documents(documents), status=status)
        except Exception as exc:  # noqa: BLE001 - source isolation boundary
            return ConnectorResult(
                status=SourceStatus(
                    name=self.name,
                    kind=self.kind,
                    ok=False,
                    error=str(exc),
                    duration_ms=int((time.monotonic() - started) * 1000),
                )
            )


class GoogleNewsConnector(Connector):
    name = "Google News RSS"
    kind = "google_news"

    def __init__(self, client: HttpClient, source_config: dict, filter_config: dict) -> None:
        self.client = client
        self.config = source_config
        self.filter_terms = (
            filter_config.get("deal_terms", []) + filter_config.get("asset_terms", [])
        )

    def fetch(self, window_start: datetime, window_end: datetime) -> ConnectorResult:
        started = time.monotonic()
        all_documents: list[Document] = []
        errors: list[str] = []
        requests = 0

        for query in self.config.get("queries", []):
            requests += 1
            url = (
                "https://news.google.com/rss/search?q="
                + quote_plus(query)
                + "&hl=zh-CN&gl=CN&ceid=CN%3Azh-Hans"
            )
            try:
                response = self.client.get(url)
                text = decode_body(response, fallback="utf-8")
                documents = _parse_rss(
                    text,
                    source_name=self.name,
                    source_kind=self.kind,
                    window_start=window_start,
                    window_end=window_end,
                )
                all_documents.extend(documents)
            except Exception as exc:  # noqa: BLE001 - keep other queries running
                errors.append(f"{query}: {exc}")

        documents = dedupe_documents(all_documents)
        matched = [
            document
            for document in documents
            if contains_any(f"{document.title} {document.summary}", self.filter_terms)
        ]
        status = SourceStatus(
            name=self.name,
            kind=self.kind,
            ok=requests > 0 and len(errors) < requests,
            fetched=len(documents),
            matched=len(matched),
            requests=requests,
            error="; ".join(errors)[:500],
            duration_ms=int((time.monotonic() - started) * 1000),
            notes=["仅作为候选发现；Google News RSS 的公开条款限定为个人非商业使用"],
        )
        return ConnectorResult(documents=documents, status=status)
