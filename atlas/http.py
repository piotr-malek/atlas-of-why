import base64
import hashlib
import json
import random
import time
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

import httpx

from atlas import config

RETRY_STATUS = {429, 500, 502, 503, 504}


@dataclass
class CachedResponse:
    url: str
    status_code: int
    headers: dict[str, str]
    content: bytes
    from_cache: bool

    @property
    def text(self) -> str:
        return self.content.decode("utf-8", errors="replace")

    def json(self):
        return json.loads(self.content)

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise httpx.HTTPStatusError(
                f"{self.status_code} for {self.url}", request=httpx.Request("GET", self.url), response=None
            )


class Http:
    def __init__(
        self,
        cache_dir: Path | None = None,
        transport: httpx.BaseTransport | None = None,
        sleep=time.sleep,
        clock=time.monotonic,
    ):
        settings = config.settings()["http"]
        self.retries: int = settings["retries"]
        self.max_retry_after_s: float = settings["max_retry_after_s"]
        self.dead_hosts: set[str] = set()
        self.intervals: dict[str, float] = settings["min_seconds_between_requests"]
        self.cache_dir = cache_dir
        self.sleep = sleep
        self.clock = clock
        self.last_call: dict[str, float] = {}
        self.client = httpx.Client(
            headers={"User-Agent": settings["user_agent"]},
            timeout=httpx.Timeout(60, connect=15),
            follow_redirects=True,
            transport=transport,
        )

    def _wait_for_host(self, host: str) -> None:
        interval = self.intervals.get(host, self.intervals["default"])
        last = self.last_call.get(host)
        if last is not None:
            remaining = interval - (self.clock() - last)
            if remaining > 0:
                self.sleep(remaining)
        self.last_call[host] = self.clock()

    def _cache_file(self, method: str, url: str, params: dict | None, body: object) -> Path | None:
        if self.cache_dir is None:
            return None
        key = json.dumps([method, url, sorted((params or {}).items()), body], default=str)
        digest = hashlib.sha256(key.encode()).hexdigest()
        return self.cache_dir / digest[:2] / f"{digest}.json"

    def request(
        self,
        method: str,
        url: str,
        *,
        params: dict | None = None,
        data: dict | None = None,
        json_body: object = None,
        headers: dict | None = None,
        secret_params: dict | None = None,
        cache: bool = True,
        max_age_s: float | None = None,
        retries: int | None = None,
        timeout_s: float | None = None,
    ) -> CachedResponse:
        path = self._cache_file(method, url, params, data if json_body is None else json_body) if cache else None
        if path and path.exists() and (max_age_s is None or time.time() - path.stat().st_mtime < max_age_s):
            stored = json.loads(path.read_text())
            body = base64.b64decode(stored["body_b64"])
            return CachedResponse(stored["url"], stored["status"], stored["headers"], body, True)
        try:
            host = urlsplit(url).hostname or ""
            host.encode("idna")
            httpx.URL(url)
        except (ValueError, httpx.InvalidURL) as error:
            raise httpx.UnsupportedProtocol(f"malformed address: {url[:200]}") from error
        if host in self.dead_hosts:
            raise httpx.ConnectError(f"{host} was unreachable earlier in this run")
        retries = self.retries if retries is None else retries
        timeout = httpx.Timeout(timeout_s, connect=min(15, timeout_s)) if timeout_s else httpx.USE_CLIENT_DEFAULT
        for attempt in range(retries + 1):
            self._wait_for_host(host)
            try:
                response = self.client.request(
                    method,
                    url,
                    params={**(params or {}), **(secret_params or {})} or None,
                    data=data,
                    json=json_body,
                    headers=headers,
                    timeout=timeout,
                )
            except httpx.TransportError:
                if attempt == retries:
                    self.dead_hosts.add(host)
                    raise
                self.sleep(2**attempt + random.random())
                continue
            if response.status_code in RETRY_STATUS and attempt < retries:
                retry_after = response.headers.get("Retry-After", "")
                wait = float(retry_after) if retry_after.isdigit() else 2**attempt + random.random()
                if wait > self.max_retry_after_s:
                    break
                self.sleep(wait)
                continue
            break
        public_url = response.url
        for name in secret_params or {}:
            public_url = public_url.copy_remove_param(name)
        result = CachedResponse(str(public_url), response.status_code, dict(response.headers), response.content, False)
        if path and response.status_code == 200:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(
                json.dumps(
                    {
                        "url": result.url,
                        "status": result.status_code,
                        "headers": result.headers,
                        "body_b64": base64.b64encode(result.content).decode(),
                    }
                )
            )
        return result

    def get(self, url: str, **kwargs) -> CachedResponse:
        return self.request("GET", url, **kwargs)

    def post(self, url: str, **kwargs) -> CachedResponse:
        return self.request("POST", url, **kwargs)
