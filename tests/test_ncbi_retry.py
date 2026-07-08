"""Tests for NCBI transient-failure retry (the outage we hit live).

Uses httpx.MockTransport so no network is touched; _rate_limit is stubbed to a
no-op to keep tests fast and hermetic.
"""

import httpx
import pytest

from primerforge.exceptions import NCBIError
from primerforge.utils import ncbi_client


@pytest.fixture(autouse=True)
def _fast(monkeypatch):
    async def _noop():
        return
    monkeypatch.setattr(ncbi_client, "_rate_limit", _noop)
    monkeypatch.setattr(ncbi_client.settings, "ncbi_backoff_base", 0.0)


def _mock_client(handler) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


@pytest.mark.asyncio
async def test_esearch_recovers_after_503(monkeypatch):
    calls = {"n": 0}

    def handler(request):
        calls["n"] += 1
        if calls["n"] == 1:
            return httpx.Response(503, text="Service Unavailable")
        return httpx.Response(200, json={
            "esearchresult": {"idlist": ["7157"], "count": "1", "retmax": "1"}
        })

    client = _mock_client(handler)
    monkeypatch.setattr(ncbi_client, "_get_client", lambda: client)

    result = await ncbi_client.esearch("gene", "TP53")
    assert result["idlist"] == ["7157"]
    assert calls["n"] == 2  # one failure, one success
    await client.aclose()


@pytest.mark.asyncio
async def test_error_in_200_body_is_retried(monkeypatch):
    calls = {"n": 0}

    def handler(request):
        calls["n"] += 1
        if calls["n"] == 1:
            # NCBI's "HTTP 200 but ERROR" behavior under load.
            return httpx.Response(200, json={"esearchresult": {"ERROR": "busy"}})
        return httpx.Response(200, json={
            "esearchresult": {"idlist": ["1"], "count": "1", "retmax": "1"}
        })

    client = _mock_client(handler)
    monkeypatch.setattr(ncbi_client, "_get_client", lambda: client)

    result = await ncbi_client.esearch("gene", "TP53")
    assert result["idlist"] == ["1"]
    assert calls["n"] == 2
    await client.aclose()


@pytest.mark.asyncio
async def test_persistent_failure_raises_ncbi_error(monkeypatch):
    monkeypatch.setattr(ncbi_client.settings, "ncbi_max_retries", 2)
    calls = {"n": 0}

    def handler(request):
        calls["n"] += 1
        return httpx.Response(503, text="down")

    client = _mock_client(handler)
    monkeypatch.setattr(ncbi_client, "_get_client", lambda: client)

    with pytest.raises(NCBIError):
        await ncbi_client.esearch("gene", "TP53")
    assert calls["n"] == 3  # initial + 2 retries
    await client.aclose()
