import json
from datetime import datetime, timezone

from pharma_daily.ai import OpenAICompatibleAIProvider, _parse_json_object
from pharma_daily.http import HttpResponse
from pharma_daily.models import Document


class FakeHttpClient:
    def post_json(self, url, *, payload, headers=None, use_cache=False):
        del url, payload, headers, use_cache
        content = json.dumps(
            {
                "results": [
                    {
                        "title": "License deal",
                        "url": "https://example.com/deal",
                        "published_at": "2026-12-24T01:00:00Z",
                        "source_name": "Example",
                        "company": "Example Bio",
                        "summary": "A therapeutic antibody license.",
                        "deal_type": "国外交易",
                        "asset": "EX-101",
                        "confidence": 0.9,
                    }
                ]
            }
        )
        body = json.dumps({"choices": [{"message": {"content": content}}]}).encode()
        return HttpResponse(
            status=200,
            body=body,
            headers={"Content-Type": "application/json"},
            url="https://example.com/v1/chat/completions",
        )


def test_ai_json_parser_accepts_fenced_object():
    parsed = _parse_json_object(
        "```json\n{\"results\": [{\"title\": \"Deal\", \"url\": \"https://example.com\"}]}\n```"
    )
    assert parsed["results"][0]["url"] == "https://example.com"


def test_ai_json_parser_falls_back_to_urls():
    parsed = _parse_json_object(
        "候选如下：https://example.com/a 和 https://example.com/b"
    )
    assert [item["url"] for item in parsed["results"]] == [
        "https://example.com/a",
        "https://example.com/b",
    ]


def test_openai_compatible_provider_discovers_documents():
    provider = OpenAICompatibleAIProvider(
        client=FakeHttpClient(),
        config={
            "enabled": True,
            "base_url": "https://example.com/v1",
            "model": "search-model",
        },
        api_key="test-key",
    )
    result = provider.discover(
        datetime(2026, 12, 23, 23, 50, tzinfo=timezone.utc),
        datetime(2026, 12, 24, 23, 50, tzinfo=timezone.utc),
    )
    assert result.status is not None and result.status.ok
    assert len(result.documents) == 1
    assert result.documents[0].url == "https://example.com/deal"
    assert result.documents[0].hints["asset"] == "EX-101"
