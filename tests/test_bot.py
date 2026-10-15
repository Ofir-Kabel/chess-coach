import httpx
import pytest

from chess_coach.bot.client import get_json


def test_get_json() -> None:
    transport = httpx.MockTransport(lambda request: httpx.Response(200, json={"ok": True}))
    with httpx.Client(transport=transport) as client:
        assert get_json(client, "https://example.test/ping") == {"ok": True}


def test_does_not_retry_a_404() -> None:
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return httpx.Response(404, json={"message": "not found"})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    with client, pytest.raises(httpx.HTTPStatusError):
        get_json(client, "https://example.test/missing")
    assert len(calls) == 1


def test_retries_a_server_error_then_succeeds(monkeypatch) -> None:
    monkeypatch.setattr(get_json.retry, "wait", lambda *_: 0)
    answers = iter([httpx.Response(503), httpx.Response(200, json={"ok": True})])

    with httpx.Client(transport=httpx.MockTransport(lambda request: next(answers))) as client:
        assert get_json(client, "https://example.test/flaky") == {"ok": True}
