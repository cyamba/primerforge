"""Async NCBI E-utilities client with rate limiting and transient-failure retry.

All E-utility calls go through ``_request_with_retry``, which centralizes rate
limiting, exponential backoff+jitter on transient failures (429/5xx, timeouts,
connection errors, and malformed-but-200 bodies), and mapping of every failure
onto the domain ``NCBIError`` so callers get one exception type.
"""

import asyncio
import random
import xml.etree.ElementTree as ET
from collections.abc import Callable
from typing import Any

import httpx
import structlog

from primerforge.exceptions import NCBIError
from primerforge.models.config import settings

logger = structlog.get_logger()

EUTILS_BASE = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"

# HTTP statuses that are worth retrying (transient on NCBI's side).
RETRYABLE_STATUS = {429, 500, 502, 503, 504}

# Lazily initialized inside the running loop (see _get_lock / _get_client) so the
# module can be imported outside an event loop and used across multiple loops
# (e.g. pytest-asyncio) without "bound to a different event loop" errors.
_lock: asyncio.Lock | None = None
_last_request_time: float = 0.0
_client: httpx.AsyncClient | None = None


class _RetryableError(Exception):
    """Internal signal that a response body was transiently invalid — retry it."""


def _get_lock() -> asyncio.Lock:
    global _lock
    if _lock is None:
        _lock = asyncio.Lock()
    return _lock


def _get_client() -> httpx.AsyncClient:
    """Return a shared AsyncClient so a multi-call gene cascade reuses connections."""
    global _client
    if _client is None or _client.is_closed:
        _client = httpx.AsyncClient(timeout=httpx.Timeout(60.0, connect=10.0))
    return _client


async def aclose() -> None:
    """Close the shared client. Called from the FastAPI lifespan on shutdown."""
    global _client
    if _client is not None and not _client.is_closed:
        await _client.aclose()
    _client = None


async def _rate_limit() -> None:
    """Enforce NCBI rate limiting, kept just below the hard cap for headroom."""
    global _last_request_time
    rate = max(0.1, settings.effective_rate_limit * settings.ncbi_rate_headroom)
    delay = 1.0 / rate
    async with _get_lock():
        now = asyncio.get_running_loop().time()
        wait = delay - (now - _last_request_time)
        if wait > 0:
            await asyncio.sleep(wait)
        _last_request_time = asyncio.get_running_loop().time()


def _base_params() -> dict:
    """Common params for all E-utility calls."""
    params = {"tool": "primerforge", "email": settings.ncbi_email}
    if settings.ncbi_api_key:
        params["api_key"] = settings.ncbi_api_key
    return params


def _backoff_delay(attempt: int) -> float:
    """Exponential backoff with jitter: base * 2**attempt + [0, base)."""
    base = settings.ncbi_backoff_base
    return base * (2 ** attempt) + random.uniform(0, base)


def _retry_after(resp: httpx.Response) -> float | None:
    """Parse a Retry-After header (seconds form) if present."""
    value = resp.headers.get("Retry-After")
    if not value:
        return None
    try:
        return max(0.0, float(value))
    except ValueError:
        return None  # HTTP-date form — fall back to computed backoff


async def _request_with_retry(
    endpoint: str,
    params: dict,
    parse: Callable[[httpx.Response], Any],
) -> Any:
    """GET an E-utility endpoint with rate limiting and retry, then parse.

    Args:
        endpoint: E-utility script name (e.g. 'esearch.fcgi')
        params: Query parameters (base params are merged in)
        parse: Callback turning the successful response into the return value.
               May raise ValueError or _RetryableError to trigger a retry.

    Returns:
        Whatever ``parse`` returns.

    Raises:
        NCBIError: On non-retryable errors or once retries are exhausted.
    """
    url = f"{EUTILS_BASE}/{endpoint}"
    merged = {**_base_params(), **params}
    max_retries = settings.ncbi_max_retries

    for attempt in range(max_retries + 1):
        last = attempt == max_retries
        await _rate_limit()

        # --- network layer ---
        try:
            resp = await _get_client().get(url, params=merged)
        except (httpx.TimeoutException, httpx.TransportError) as e:
            if last:
                raise NCBIError(f"{endpoint} network error after retries: {e}") from e
            logger.warning("ncbi_retry", endpoint=endpoint, attempt=attempt, reason=str(e))
            await asyncio.sleep(_backoff_delay(attempt))
            continue

        # --- retryable HTTP status ---
        if resp.status_code in RETRYABLE_STATUS:
            if last:
                raise NCBIError(f"{endpoint} returned HTTP {resp.status_code} after retries")
            delay = _retry_after(resp) or _backoff_delay(attempt)
            logger.warning(
                "ncbi_retry", endpoint=endpoint, attempt=attempt, status=resp.status_code
            )
            await asyncio.sleep(delay)
            continue

        # --- non-retryable HTTP errors (4xx other than 429) ---
        try:
            resp.raise_for_status()
        except httpx.HTTPError as e:
            raise NCBIError(f"{endpoint} failed: {e}") from e

        # --- parse (JSON decode / error-in-200 bodies are retryable) ---
        try:
            return parse(resp)
        except (ValueError, _RetryableError) as e:
            if last:
                raise NCBIError(f"{endpoint} returned an unparseable/error body: {e}") from e
            logger.warning("ncbi_retry", endpoint=endpoint, attempt=attempt, reason=str(e))
            await asyncio.sleep(_backoff_delay(attempt))
            continue

    # Unreachable: the loop always returns or raises.
    raise NCBIError(f"{endpoint} exhausted retries")


async def esearch(db: str, term: str, retmax: int = 20) -> dict:
    """Search an Entrez database and return UIDs.

    Args:
        db: Database name (e.g. 'gene', 'nuccore')
        term: Search query
        retmax: Maximum results to return

    Returns:
        Dict with 'idlist', 'count', 'retmax' keys
    """

    def parse(resp: httpx.Response) -> dict:
        data = resp.json()
        result = data.get("esearchresult", {})
        # NCBI often returns HTTP 200 with an ERROR field under load — retry it
        # rather than misreporting it upstream as an empty (gene-not-found) result.
        if "ERROR" in result:
            raise _RetryableError(str(result["ERROR"]))
        return {
            "idlist": result.get("idlist", []),
            "count": int(result.get("count", 0)),
            "retmax": int(result.get("retmax", 0)),
        }

    return await _request_with_retry(
        "esearch.fcgi",
        {"db": db, "term": term, "retmax": retmax, "retmode": "json"},
        parse,
    )


async def efetch(
    db: str,
    ids: list[str],
    rettype: str = "xml",
    retmode: str = "xml",
) -> str:
    """Fetch records from an Entrez database.

    Args:
        db: Database name
        ids: List of UIDs
        rettype: Return type
        retmode: Return mode

    Returns:
        Raw response text
    """
    return await _request_with_retry(
        "efetch.fcgi",
        {"db": db, "id": ",".join(ids), "rettype": rettype, "retmode": retmode},
        lambda resp: resp.text,
    )


async def efetch_fasta(db: str, accession: str) -> str:
    """Fetch a sequence in FASTA format.

    Args:
        db: Database name (e.g. 'nuccore')
        accession: Accession number

    Returns:
        FASTA formatted sequence
    """
    return await efetch(db, [accession], rettype="fasta", retmode="text")


async def esummary(db: str, ids: list[str]) -> list[dict]:
    """Get document summaries for UIDs.

    Args:
        db: Database name
        ids: List of UIDs

    Returns:
        List of summary dicts
    """

    def parse(resp: httpx.Response) -> list[dict]:
        data = resp.json()
        result = data.get("result", {})
        uid_list = result.get("uids", [])
        return [result[uid] for uid in uid_list if uid in result]

    return await _request_with_retry(
        "esummary.fcgi",
        {"db": db, "id": ",".join(ids), "retmode": "json"},
        parse,
    )


async def elink(
    dbfrom: str,
    db: str,
    ids: list[str],
    linkname: str = "",
) -> list[str]:
    """Find linked records between Entrez databases.

    Args:
        dbfrom: Source database
        db: Target database
        ids: Source UIDs
        linkname: Specific link name (optional)

    Returns:
        List of linked UIDs in target database
    """
    params = {"dbfrom": dbfrom, "db": db, "id": ",".join(ids), "retmode": "json"}
    if linkname:
        params["linkname"] = linkname

    def parse(resp: httpx.Response) -> list[str]:
        data = resp.json()
        linked_ids = []
        for linkset in data.get("linksets", []):
            for linksetdb in linkset.get("linksetdbs", []):
                for link in linksetdb.get("links", []):
                    linked_ids.append(str(link))
        return linked_ids

    return await _request_with_retry("elink.fcgi", params, parse)


def parse_genbank_xml(xml_text: str) -> dict:
    """Parse a GenBank XML record into a simplified dict.

    Args:
        xml_text: Raw XML from EFetch

    Returns:
        Dict with parsed gene/sequence info
    """
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError as e:
        raise NCBIError(f"Failed to parse GenBank XML: {e}") from e

    result = {"features": [], "sequence": "", "accession": "", "organism": "", "length": 0}

    seq_elem = root.find(".//GBSeq")
    if seq_elem is None:
        return result

    result["accession"] = seq_elem.findtext("GBSeq_primary-accession", "")
    result["organism"] = seq_elem.findtext("GBSeq_organism", "")
    result["length"] = int(seq_elem.findtext("GBSeq_length", "0"))
    result["sequence"] = seq_elem.findtext("GBSeq_sequence", "").upper()
    result["definition"] = seq_elem.findtext("GBSeq_definition", "")

    for feat in seq_elem.findall(".//GBFeature"):
        feature_key = feat.findtext("GBFeature_key", "")
        location = feat.findtext("GBFeature_location", "")
        qualifiers = {}
        for qual in feat.findall(".//GBQualifier"):
            qname = qual.findtext("GBQualifier_name", "")
            qvalue = qual.findtext("GBQualifier_value", "")
            qualifiers[qname] = qvalue
        result["features"].append({
            "key": feature_key,
            "location": location,
            "qualifiers": qualifiers,
        })

    return result
