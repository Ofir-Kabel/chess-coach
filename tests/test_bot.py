import httpx

from chess_coach.bot.client import get_json


def test_get_json() -> None:
    transport = httpx.MockTransport(lambda request: httpx.Response(200, json={"ok": True}))
    with httpx.Client(transport=transport) as client:
        assert get_json(client, "https://example.test/ping") == {"ok": True}
