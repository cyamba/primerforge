"""Async NCBI E-utilities client with rate limiting."""

import asyncio
import xml.etree.ElementTree as ET

import httpx
import structlog

from primerforge.exceptions import NCBIError
from primerforge.models.config import settings

logger = structlog.get_logger()

EUTILS_BASE = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"

_rate_semaphore: asyncio.Semaphore | None = None
_last_request_time: float = 0.0
_lock = asyncio.Lock()


async def _rate_limit() -> None:
    """Enforce NCBI rate limiting."""
    global _last_request_time
    delay = 1.0 / settings.effective_rate_limit
    async with _lock:
        now = asyncio.get_event_loop().time()
        wait = delay - (now - _last_request_time)
        if wait > 0:
            await asyncio.sleep(wait)
        _last_request_time = asyncio.get_event_loop().time()


def _base_params() -> dict:
    """Common params for all E-utility calls."""
    params = {"tool": "primerforge", "email": settings.ncbi_email}
    if settings.ncbi_api_key:
        params["api_key"] = settings.ncbi_api_key
    return params


async def esearch(db: str, term: str, retmax: int = 20) -> dict:
    """Search an Entrez database and return UIDs.

    Args:
        db: Database name (e.g. 'gene', 'nuccore')
        term: Search query
        retmax: Maximum results to return

    Returns:
        Dict with 'idlist', 'count', 'retmax' keys
    """
    await _rate_limit()
    params = {**_base_params(), "db": db, "term": term, "retmax": retmax, "retmode": "json"}

    async with httpx.AsyncClient(timeout=30.0) as client:
        try:
            resp = await client.get(f"{EUTILS_BASE}/esearch.fcgi", params=params)
            resp.raise_for_status()
            data = resp.json()
            result = data.get("esearchresult", {})
            return {
                "idlist": result.get("idlist", []),
                "count": int(result.get("count", 0)),
                "retmax": int(result.get("retmax", 0)),
            }
        except httpx.HTTPError as e:
            raise NCBIError(f"ESearch failed for {db}/{term}: {e}") from e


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
    await _rate_limit()
    params = {
        **_base_params(),
        "db": db,
        "id": ",".join(ids),
        "rettype": rettype,
        "retmode": retmode,
    }

    async with httpx.AsyncClient(timeout=60.0) as client:
        try:
            resp = await client.get(f"{EUTILS_BASE}/efetch.fcgi", params=params)
            resp.raise_for_status()
            return resp.text
        except httpx.HTTPError as e:
            raise NCBIError(f"EFetch failed for {db}/{ids}: {e}") from e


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
    await _rate_limit()
    params = {
        **_base_params(),
        "db": db,
        "id": ",".join(ids),
        "retmode": "json",
    }

    async with httpx.AsyncClient(timeout=30.0) as client:
        try:
            resp = await client.get(f"{EUTILS_BASE}/esummary.fcgi", params=params)
            resp.raise_for_status()
            data = resp.json()
            result = data.get("result", {})
            uid_list = result.get("uids", [])
            return [result[uid] for uid in uid_list if uid in result]
        except httpx.HTTPError as e:
            raise NCBIError(f"ESummary failed for {db}/{ids}: {e}") from e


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
    await _rate_limit()
    params = {
        **_base_params(),
        "dbfrom": dbfrom,
        "db": db,
        "id": ",".join(ids),
        "retmode": "json",
    }
    if linkname:
        params["linkname"] = linkname

    async with httpx.AsyncClient(timeout=30.0) as client:
        try:
            resp = await client.get(f"{EUTILS_BASE}/elink.fcgi", params=params)
            resp.raise_for_status()
            data = resp.json()
            linked_ids = []
            for linkset in data.get("linksets", []):
                for linksetdb in linkset.get("linksetdbs", []):
                    for link in linksetdb.get("links", []):
                        linked_ids.append(str(link))
            return linked_ids
        except httpx.HTTPError as e:
            raise NCBIError(f"ELink failed {dbfrom}->{db}/{ids}: {e}") from e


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
