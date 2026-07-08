"""Gene resolution: symbol/ID → sequence + exon boundaries + metadata."""

import re

import structlog

from primerforge.exceptions import GeneNotFoundError, NCBIError, SequenceError
from primerforge.models.config import settings
from primerforge.models.gene import ExonInfo, GeneResult, TranscriptInfo
from primerforge.utils import ncbi_client
from primerforge.utils.cache import TTLCache

logger = structlog.get_logger()

# RefSeq/gene records are effectively static, so memoize the (expensive) ~5-6-call
# NCBI cascade. Only successful results are cached (errors are never stored).
_gene_cache = TTLCache(ttl=settings.gene_cache_ttl, max_size=settings.gene_cache_max_size)


async def resolve_gene(
    query: str,
    organism: str = "Homo sapiens",
    transcript_variant: str | None = None,
) -> GeneResult:
    """Resolve a gene symbol, ID, or accession to sequence + metadata.

    Results are cached (TTL from settings) so repeat lookups of the same gene skip
    the NCBI round trip entirely — lower latency, lower rate-limit risk, lower cost.

    Args:
        query: Gene symbol (e.g. 'BRCA1'), NCBI Gene ID (e.g. '672'),
               or RefSeq accession (e.g. 'NM_007294.4')
        organism: Organism name for disambiguation
        transcript_variant: Specific transcript accession (optional)

    Returns:
        GeneResult with sequence, exon map, and metadata

    Raises:
        GeneNotFoundError: If the gene cannot be found
        NCBIError: For NCBI API errors
    """
    logger.info("resolving_gene", query=query, organism=organism)

    caching = settings.gene_cache_ttl > 0
    cache_key = (query.strip().upper(), organism.strip().lower(), transcript_variant or "")
    if caching:
        cached = await _gene_cache.get(cache_key)
        if cached is not None:
            logger.info("gene_cache_hit", query=query, organism=organism)
            return cached

    result = await _resolve_gene_uncached(query, organism, transcript_variant)

    if caching:
        await _gene_cache.set(cache_key, result)
    return result


async def _resolve_gene_uncached(
    query: str,
    organism: str,
    transcript_variant: str | None,
) -> GeneResult:
    """Dispatch to the right resolver based on the query's shape."""
    if query.startswith("NM_") or query.startswith("NR_") or query.startswith("XM_"):
        return await _resolve_by_accession(query, organism)
    elif query.isdigit():
        return await _resolve_by_gene_id(int(query), organism, transcript_variant)
    else:
        return await _resolve_by_symbol(query, organism, transcript_variant)


async def _resolve_by_symbol(
    symbol: str,
    organism: str,
    transcript_variant: str | None = None,
) -> GeneResult:
    """Resolve a gene by its official symbol."""
    # Search NCBI Gene
    term = f'{symbol}[Gene Name] AND "{organism}"[Organism]'
    search_result = await ncbi_client.esearch("gene", term, retmax=5)

    if not search_result["idlist"]:
        # Try broader search
        term = f'{symbol}[All Fields] AND "{organism}"[Organism]'
        search_result = await ncbi_client.esearch("gene", term, retmax=5)

    if not search_result["idlist"]:
        raise GeneNotFoundError(symbol, organism)

    gene_id = int(search_result["idlist"][0])
    return await _resolve_by_gene_id(gene_id, organism, transcript_variant)


async def _resolve_by_gene_id(
    gene_id: int,
    organism: str,
    transcript_variant: str | None = None,
) -> GeneResult:
    """Resolve a gene by its NCBI Gene ID."""
    # Get gene summary
    summaries = await ncbi_client.esummary("gene", [str(gene_id)])
    if not summaries:
        raise GeneNotFoundError(str(gene_id), organism)

    gene_info = summaries[0]
    symbol = gene_info.get("name", str(gene_id))
    full_name = gene_info.get("description", "")
    tax_id = int(gene_info.get("taxid", 0))
    org_name = gene_info.get("organism", {}).get("scientificname", organism)

    # Find linked RefSeq mRNA transcripts
    linked_nuccore = await ncbi_client.elink(
        dbfrom="gene",
        db="nuccore",
        ids=[str(gene_id)],
        linkname="gene_nuccore_refseqrna",
    )

    if not linked_nuccore:
        raise GeneNotFoundError(
            str(gene_id), f"No RefSeq mRNA transcripts found for gene {symbol}"
        )

    # Select the best transcript
    accession = transcript_variant or await _select_best_transcript(
        linked_nuccore, symbol
    )

    # Fetch the full record
    return await _fetch_transcript_record(
        accession=accession,
        gene_id=gene_id,
        symbol=symbol,
        full_name=full_name,
        organism=org_name,
        tax_id=tax_id,
    )


async def _resolve_by_accession(accession: str, organism: str) -> GeneResult:
    """Resolve directly from a RefSeq mRNA accession."""
    # Get summary to find gene ID
    search_result = await ncbi_client.esearch("nuccore", accession, retmax=1)
    if not search_result["idlist"]:
        raise GeneNotFoundError(accession, organism)

    nuccore_id = search_result["idlist"][0]
    summaries = await ncbi_client.esummary("nuccore", [nuccore_id])

    gene_id = 0
    symbol = accession
    full_name = ""
    tax_id = 0

    if summaries:
        title = summaries[0].get("title", "")
        # Try to extract gene symbol from title
        match = re.search(r"\((\w+)\)", title)
        if match:
            symbol = match.group(1)
        tax_id = int(summaries[0].get("taxid", 0))

    # Try to link back to Gene database
    gene_links = await ncbi_client.elink(
        dbfrom="nuccore", db="gene", ids=[nuccore_id]
    )
    if gene_links:
        gene_id = int(gene_links[0])
        gene_summaries = await ncbi_client.esummary("gene", [str(gene_id)])
        if gene_summaries:
            symbol = gene_summaries[0].get("name", symbol)
            full_name = gene_summaries[0].get("description", "")

    return await _fetch_transcript_record(
        accession=accession,
        gene_id=gene_id,
        symbol=symbol,
        full_name=full_name,
        organism=organism,
        tax_id=tax_id,
    )


async def _select_best_transcript(
    nuccore_ids: list[str], gene_symbol: str
) -> str:
    """Select the best (canonical) transcript from a list.

    Preference order:
    1. NM_ accessions (curated) over XM_ (predicted)
    2. Longest transcript
    3. Lowest version number ambiguity
    """
    summaries = await ncbi_client.esummary("nuccore", nuccore_ids[:10])

    nm_transcripts = []
    xm_transcripts = []

    for summary in summaries:
        acc = summary.get("accessionversion", summary.get("caption", ""))
        length = int(summary.get("slen", 0))
        if acc.startswith("NM_"):
            nm_transcripts.append((acc, length))
        elif acc.startswith("XM_"):
            xm_transcripts.append((acc, length))

    # Prefer NM_ (curated), then longest
    candidates = nm_transcripts or xm_transcripts
    if not candidates:
        raise GeneNotFoundError(
            gene_symbol, "No suitable mRNA transcripts found"
        )

    candidates.sort(key=lambda x: x[1], reverse=True)
    return candidates[0][0]


async def _fetch_transcript_record(
    accession: str,
    gene_id: int,
    symbol: str,
    full_name: str,
    organism: str,
    tax_id: int,
) -> GeneResult:
    """Fetch full transcript record and extract exon information."""
    # Fetch GenBank XML for exon structure
    xml_text = await ncbi_client.efetch("nuccore", [accession], rettype="gb", retmode="xml")
    record = ncbi_client.parse_genbank_xml(xml_text)

    sequence = record.get("sequence", "")
    if not sequence:
        # Fallback: fetch FASTA
        fasta_text = await ncbi_client.efetch_fasta("nuccore", accession)
        lines = fasta_text.strip().split("\n")
        sequence = "".join(line.strip() for line in lines[1:] if not line.startswith(">"))

    if len(sequence) < 50:
        raise SequenceError(f"Sequence too short ({len(sequence)} bp) for {accession}")

    # Extract exon and CDS information from features
    exons, cds_start, cds_end = _extract_exon_info(record.get("features", []))

    # Calculate exon junction positions
    junctions = []
    for i in range(len(exons) - 1):
        junctions.append(exons[i].end)

    transcript = TranscriptInfo(
        accession=accession,
        length=len(sequence),
        cds_start=cds_start,
        cds_end=cds_end,
        exons=exons,
    )

    logger.info(
        "gene_resolved",
        symbol=symbol,
        accession=accession,
        length=len(sequence),
        exons=len(exons),
        junctions=len(junctions),
    )

    return GeneResult(
        gene_id=gene_id,
        symbol=symbol,
        name=full_name,
        organism=organism,
        taxonomy_id=tax_id,
        transcript=transcript,
        sequence=sequence.upper(),
        exon_junction_positions=junctions,
    )


def _extract_exon_info(features: list[dict]) -> tuple[list[ExonInfo], int | None, int | None]:
    """Extract exon boundaries and CDS from GenBank features.

    Returns:
        Tuple of (exons, cds_start, cds_end)
    """
    exons = []
    cds_start = None
    cds_end = None

    for feat in features:
        if feat["key"] == "exon":
            location = feat["location"]
            # Parse location like "1..234" or "complement(1..234)"
            coords = _parse_location(location)
            if coords:
                start, end = coords
                exon_num = len(exons) + 1
                number_qual = feat.get("qualifiers", {}).get("number", "")
                if number_qual and number_qual.isdigit():
                    exon_num = int(number_qual)
                exons.append(ExonInfo(
                    number=exon_num,
                    start=start,
                    end=end,
                    length=end - start,
                ))

        elif feat["key"] == "CDS":
            location = feat["location"]
            # For CDS, get the overall span
            coords = _parse_location_span(location)
            if coords:
                cds_start, cds_end = coords

    # Sort exons by start position
    exons.sort(key=lambda e: e.start)

    # Re-number if needed
    for i, exon in enumerate(exons):
        exon.number = i + 1

    return exons, cds_start, cds_end


def _parse_location(location: str) -> tuple[int, int] | None:
    """Parse a simple GenBank location string to (start, end) 0-based."""
    # Remove complement/join wrappers for simple cases
    location = location.replace("<", "").replace(">", "")
    match = re.search(r"(\d+)\.\.(\d+)", location)
    if match:
        # GenBank uses 1-based, convert to 0-based
        start = int(match.group(1)) - 1
        end = int(match.group(2))
        return (start, end)
    return None


def _parse_location_span(location: str) -> tuple[int, int] | None:
    """Parse a possibly complex location and return the overall span."""
    location = location.replace("<", "").replace(">", "")
    numbers = [int(x) for x in re.findall(r"\d+", location)]
    if len(numbers) >= 2:
        return (min(numbers) - 1, max(numbers))
    return None
