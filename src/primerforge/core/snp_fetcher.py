"""SNP fetching and sequence masking for SNP-aware primer design."""

import structlog

from primerforge.models.config import settings
from primerforge.models.gene import SNPInfo, SNPMaskResult

logger = structlog.get_logger()

# Surfaced to the user (via SNPMaskResult.warning and the SSE snps_masked event)
# so "SNP-aware"/qPCR runs never claim masking that didn't happen.
SNP_MASKING_UNAVAILABLE = (
    "SNP masking not yet implemented — proceeding without masking. "
    "(Real dbSNP masking requires genomic→mRNA coordinate mapping; planned.)"
)


async def fetch_snps(
    accession: str,
    start: int = 0,
    end: int | None = None,
    maf_threshold: float | None = None,
) -> list[SNPInfo]:
    """Return common SNPs for a transcript region.

    NOTE: real dbSNP masking is not yet implemented. dbSNP returns SNPs in
    *genomic* coordinates, which must be mapped onto the mRNA transcript before
    masking — non-trivial and deferred to its own task. To avoid generating
    fragile dbSNP traffic whose result we would discard, this short-circuits
    before any network call and returns an empty list.

    Args:
        accession: RefSeq accession (e.g. NM_007294.4)
        start: Start position (0-based)
        end: End position (exclusive), None for full length
        maf_threshold: Minimum minor allele frequency (default from settings)

    Returns:
        Empty list (see note above).
    """
    if maf_threshold is None:
        maf_threshold = settings.snp_maf_threshold

    # TODO: implement dbSNP XML parsing + genomic→mRNA coordinate mapping, then
    # esearch/efetch dbSNP for `accession` and filter by `maf_threshold`.
    logger.warning("snp_masking_unavailable", accession=accession)
    return []


async def fetch_and_mask(
    sequence: str,
    accession: str,
    start: int = 0,
    maf_threshold: float | None = None,
) -> SNPMaskResult:
    """Fetch SNPs and mask the sequence at polymorphic positions.

    This is the primary interface for SNP-aware primer design. When real masking
    is available, positions with common SNPs (MAF >= threshold) are replaced with
    'N' so Primer3 avoids placing primers there. Until then it returns the
    sequence unmasked with an honest ``warning`` set (rather than silently
    pretending it masked something).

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

    result = mask_sequence(sequence, snps)
    if not snps:
        result.warning = SNP_MASKING_UNAVAILABLE
    return result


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
