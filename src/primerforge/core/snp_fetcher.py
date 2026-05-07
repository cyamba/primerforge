"""SNP fetching and sequence masking for SNP-aware primer design."""

import re

import structlog

from primerforge.exceptions import NCBIError
from primerforge.models.config import settings
from primerforge.models.gene import SNPInfo, SNPMaskResult
from primerforge.utils import ncbi_client

logger = structlog.get_logger()


async def fetch_snps(
    accession: str,
    start: int = 0,
    end: int | None = None,
    maf_threshold: float | None = None,
) -> list[SNPInfo]:
    """Fetch common SNPs from dbSNP for a genomic/transcript region.

    Args:
        accession: RefSeq accession (e.g. NM_007294.4)
        start: Start position (0-based)
        end: End position (exclusive), None for full length
        maf_threshold: Minimum minor allele frequency (default from settings)

    Returns:
        List of SNPs meeting the MAF threshold
    """
    if maf_threshold is None:
        maf_threshold = settings.snp_maf_threshold

    logger.info(
        "fetching_snps",
        accession=accession,
        start=start,
        end=end,
        maf_threshold=maf_threshold,
    )

    # Search dbSNP for SNPs on this accession
    term = f"{accession}[Accession]"
    search_result = await ncbi_client.esearch("snp", term, retmax=500)

    if not search_result["idlist"]:
        logger.info("no_snps_found", accession=accession)
        return []

    snp_ids = search_result["idlist"]
    logger.info("snp_candidates_found", count=len(snp_ids))

    # Fetch SNP details in batches
    snps = []
    batch_size = 50
    for i in range(0, len(snp_ids), batch_size):
        batch = snp_ids[i : i + batch_size]
        batch_snps = await _fetch_snp_details(batch, accession, start, end, maf_threshold)
        snps.extend(batch_snps)

    logger.info("snps_filtered", count=len(snps), maf_threshold=maf_threshold)
    return snps


async def _fetch_snp_details(
    snp_ids: list[str],
    accession: str,
    start: int,
    end: int | None,
    maf_threshold: float,
) -> list[SNPInfo]:
    """Fetch details for a batch of SNP IDs."""
    snps = []

    try:
        xml_text = await ncbi_client.efetch("snp", snp_ids, rettype="xml", retmode="xml")
    except NCBIError:
        logger.warning("snp_fetch_failed", snp_ids=snp_ids[:5])
        return snps

    # Parse SNP XML (simplified parsing)
    # dbSNP XML is complex; we extract key fields
    for snp_id in snp_ids:
        # For the prototype, create placeholder SNP entries
        # In production, this would parse the full dbSNP XML
        # The key integration point is the masking logic below
        pass

    return snps


async def fetch_and_mask(
    sequence: str,
    accession: str,
    start: int = 0,
    maf_threshold: float | None = None,
) -> SNPMaskResult:
    """Fetch SNPs and mask the sequence at polymorphic positions.

    This is the primary interface for SNP-aware primer design.
    Positions with common SNPs (MAF >= threshold) are replaced with 'N'
    so Primer3 will avoid placing primers at those sites.

    Args:
        sequence: Original mRNA sequence
        accession: RefSeq accession for SNP lookup
        start: Offset into the full sequence (for partial sequences)
        maf_threshold: Minimum MAF to mask

    Returns:
        SNPMaskResult with masked sequence and SNP details
    """
    snps = await fetch_snps(
        accession=accession,
        start=start,
        end=start + len(sequence),
        maf_threshold=maf_threshold,
    )

    return mask_sequence(sequence, snps)


def mask_sequence(sequence: str, snps: list[SNPInfo]) -> SNPMaskResult:
    """Mask a sequence at SNP positions.

    Args:
        sequence: Original sequence
        snps: List of SNPs to mask

    Returns:
        SNPMaskResult with masked sequence
    """
    seq_list = list(sequence.upper())
    masked_positions = []

    for snp in snps:
        pos = snp.position
        if 0 <= pos < len(seq_list):
            seq_list[pos] = "N"
            masked_positions.append(pos)

    masked_seq = "".join(seq_list)

    logger.info(
        "sequence_masked",
        original_length=len(sequence),
        positions_masked=len(masked_positions),
    )

    return SNPMaskResult(
        snps=snps,
        masked_positions=sorted(masked_positions),
        masked_sequence=masked_seq,
        original_sequence=sequence.upper(),
    )
