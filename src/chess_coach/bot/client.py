"""HTTP client for external APIs, with timeouts and automatic retries."""

import httpx
from tenacity import retry, retry_if_exception, stop_after_attempt, wait_exponential

from ..config import settings


def make_client(**kwargs) -> httpx.Client:
    headers = {"Authorization": f"Bearer {settings.api_key}"} if settings.api_key else {}
    return httpx.Client(timeout=settings.http_timeout, headers=headers, **kwargs)


def is_transient(exc: BaseException) -> bool:
    """Network problems, 429 and 5xx are worth retrying; other 4xx (e.g. 404) never succeed."""
    if isinstance(exc, httpx.HTTPStatusError):
        status = exc.response.status_code
        return status == 429 or status >= 500
    return isinstance(exc, httpx.TransportError)


@retry(
    retry=retry_if_exception(is_transient),
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, max=10),
    reraise=True,
)
def get_json(client: httpx.Client, url: str, **params) -> dict:
    response = client.get(url, params=params)
    response.raise_for_status()
    return response.json()
