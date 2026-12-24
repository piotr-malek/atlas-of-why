import httpx
import pytest

from atlas import config
from atlas.http import Http


class FakeClock:
    def __init__(self):
        self.now = 0.0
        self.slept: list[float] = []

    def sleep(self, seconds: float) -> None:
        self.slept.append(seconds)
        self.now += seconds

    def __call__(self) -> float:
        return self.now


def make(handler, tmp_path=None):
    clock = FakeClock()
    http = Http(cache_dir=tmp_path, transport=httpx.MockTransport(handler), sleep=clock.sleep, clock=clock)
    return http, clock


def test_sends_project_user_agent():
    seen = []
    http, _ = make(lambda request: seen.append(request.headers["User-Agent"]) or httpx.Response(200, text="ok"))
    http.get("https://example.org/a", cache=False)
    assert seen == [config.settings()["http"]["user_agent"]]


def test_retries_429_honouring_retry_after():
    responses = iter([httpx.Response(429, headers={"Retry-After": "7"}), httpx.Response(200, text="done")])
    http, clock = make(lambda request: next(responses))
    response = http.get("https://example.org/a", cache=False)
    assert response.status_code == 200
    assert 7 in clock.slept


def test_gives_up_after_configured_retries():
    calls = []
    http, _ = make(lambda request: calls.append(1) or httpx.Response(503))
    assert http.get("https://example.org/a", cache=False).status_code == 503
    assert len(calls) == config.settings()["http"]["retries"] + 1


def test_waits_between_calls_to_the_same_host():
    http, clock = make(lambda request: httpx.Response(200))
    http.get("https://query.wikidata.org/a", cache=False)
    http.get("https://query.wikidata.org/b", cache=False)
    assert clock.slept == [config.settings()["http"]["min_seconds_between_requests"]["query.wikidata.org"]]


def test_caches_successful_responses_including_binary(tmp_path):
    calls = []
    body = bytes(range(256))
    http, _ = make(lambda request: calls.append(1) or httpx.Response(200, content=body), tmp_path)
    first = http.get("https://example.org/img", params={"w": 1})
    second = http.get("https://example.org/img", params={"w": 1})
    assert len(calls) == 1
    assert not first.from_cache and second.from_cache
    assert second.content == body


def test_does_not_cache_errors(tmp_path):
    calls = []
    http, _ = make(lambda request: calls.append(1) or httpx.Response(404), tmp_path)
    http.get("https://example.org/missing")
    http.get("https://example.org/missing")
    assert len(calls) == 2


def test_gives_up_at_once_when_retry_after_is_too_long():
    calls = []
    http, clock = make(lambda request: calls.append(1) or httpx.Response(429, headers={"Retry-After": "3600"}))
    assert http.get("https://example.org/a", cache=False).status_code == 429
    assert (len(calls), clock.slept) == (1, [])


def test_per_call_retries_and_an_unreachable_host_is_skipped_for_the_rest_of_the_run():
    calls = []

    def handler(request):
        calls.append(request.url.path)
        raise httpx.ConnectTimeout("down")

    http, _ = make(handler)
    with pytest.raises(httpx.ConnectTimeout):
        http.get("https://dead.example/robots.txt", cache=False, retries=1, timeout_s=5)
    assert calls == ["/robots.txt", "/robots.txt"]
    with pytest.raises(httpx.ConnectError):
        http.get("https://dead.example/page", cache=False)
    assert calls == ["/robots.txt", "/robots.txt"]


@pytest.mark.parametrize("url", [f"https://example.org{'a' * 80}/x", "https://[broken/x"])
def test_malformed_address_is_an_ordinary_http_error(url):
    http, _ = make(lambda request: httpx.Response(200))
    with pytest.raises(httpx.HTTPError):
        http.get(url, cache=False)
