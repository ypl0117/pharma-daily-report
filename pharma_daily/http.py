from __future__ import annotations

import hashlib
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass
class HttpResponse:
    status: int
    body: bytes
    headers: dict[str, str]
    url: str
    from_cache: bool = False


class HttpClient:
    def __init__(
        self,
        cache_dir: Path,
        user_agent: str,
        timeout: int = 25,
        retries: int = 2,
        backoff_seconds: float = 1.5,
        rate_limit_seconds: float = 0.5,
        force_refresh: bool = False,
    ) -> None:
        self.cache_dir = cache_dir
        self.user_agent = user_agent
        self.timeout = timeout
        self.retries = retries
        self.backoff_seconds = backoff_seconds
        self.rate_limit_seconds = rate_limit_seconds
        self.force_refresh = force_refresh
        self._last_request_by_host: dict[str, float] = {}
        self.request_count = 0

    def _cache_path(self, method: str, url: str, body: bytes | None) -> Path:
        digest = hashlib.sha256()
        digest.update(method.encode("utf-8"))
        digest.update(b"\0")
        digest.update(url.encode("utf-8"))
        digest.update(b"\0")
        digest.update(body or b"")
        return self.cache_dir / f"{digest.hexdigest()}.response"

    def _read_cache(self, path: Path) -> HttpResponse | None:
        if not path.exists():
            return None
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
            return HttpResponse(
                status=int(payload["status"]),
                body=payload["body"].encode("latin1"),
                headers=payload.get("headers", {}),
                url=payload["url"],
                from_cache=True,
            )
        except (OSError, ValueError, KeyError):
            return None

    def _write_cache(self, path: Path, response: HttpResponse) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "status": response.status,
            "body": response.body.decode("latin1"),
            "headers": response.headers,
            "url": response.url,
        }
        path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")

    def request(
        self,
        method: str,
        url: str,
        *,
        headers: dict[str, str] | None = None,
        data: bytes | None = None,
        use_cache: bool = True,
    ) -> HttpResponse:
        method = method.upper()
        cache_path = self._cache_path(method, url, data)
        if use_cache and not self.force_refresh:
            cached = self._read_cache(cache_path)
            if cached is not None:
                return cached

        host = urllib.parse.urlsplit(url).netloc
        last_request = self._last_request_by_host.get(host, 0.0)
        wait = self.rate_limit_seconds - (time.monotonic() - last_request)
        if wait > 0:
            time.sleep(wait)

        request_headers = {
            "User-Agent": self.user_agent,
            "Accept": "application/json, application/xml, text/xml, text/html;q=0.9, */*;q=0.8",
        }
        if headers:
            request_headers.update(headers)

        error: Exception | None = None
        for attempt in range(self.retries + 1):
            try:
                request = urllib.request.Request(
                    url,
                    data=data,
                    headers=request_headers,
                    method=method,
                )
                with urllib.request.urlopen(request, timeout=self.timeout) as response:
                    body = response.read()
                    result = HttpResponse(
                        status=response.status,
                        body=body,
                        headers={key: value for key, value in response.headers.items()},
                        url=response.geturl(),
                    )
                self._last_request_by_host[host] = time.monotonic()
                self.request_count += 1
                if use_cache:
                    self._write_cache(cache_path, result)
                return result
            except (urllib.error.URLError, TimeoutError, OSError) as exc:
                error = exc
                if attempt < self.retries:
                    time.sleep(self.backoff_seconds * (2**attempt))
        raise RuntimeError(f"HTTP {method} failed for {url}: {error}") from error

    def get(
        self,
        url: str,
        *,
        params: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
        use_cache: bool = True,
    ) -> HttpResponse:
        if params:
            query = urllib.parse.urlencode(params, doseq=True)
            separator = "&" if "?" in url else "?"
            url = f"{url}{separator}{query}"
        return self.request("GET", url, headers=headers, use_cache=use_cache)

    def post_form(
        self,
        url: str,
        *,
        fields: dict[str, Any],
        headers: dict[str, str] | None = None,
        use_cache: bool = True,
    ) -> HttpResponse:
        body = urllib.parse.urlencode(fields).encode("utf-8")
        merged = {"Content-Type": "application/x-www-form-urlencoded; charset=UTF-8"}
        if headers:
            merged.update(headers)
        return self.request("POST", url, headers=merged, data=body, use_cache=use_cache)

    def post_json(
        self,
        url: str,
        *,
        payload: dict[str, Any],
        headers: dict[str, str] | None = None,
        use_cache: bool = False,
    ) -> HttpResponse:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        merged = {"Content-Type": "application/json"}
        if headers:
            merged.update(headers)
        return self.request("POST", url, headers=merged, data=body, use_cache=use_cache)


def decode_body(response: HttpResponse, fallback: str = "utf-8") -> str:
    content_type = response.headers.get("Content-Type", "")
    charset = fallback
    for part in content_type.split(";"):
        part = part.strip()
        if part.lower().startswith("charset="):
            charset = part.split("=", 1)[1].strip("\"'")
            break
    try:
        return response.body.decode(charset)
    except (LookupError, UnicodeDecodeError):
        return response.body.decode("utf-8", errors="replace")
