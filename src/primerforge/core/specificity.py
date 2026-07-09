"""Primer specificity checking via local BLAST+."""

import structlog

from primerforge.exceptions import BlastError
from primerforge.models.blast import BlastHit, PotentialAmplicon, SpecificityResult
from primerforge.models.primer import PrimerPair
from primerforge.utils.blast_runner import find_blast_db, run_blastn

logger = structlog.get_logger()

# Maximum distance between forward and reverse hits to be considered an amplicon
MAX_AMPLICON_SIZE = 5000


async def check_specificity(
    pair: PrimerPair,
    organism: str = "Homo sapiens",
    database: str | None = None,
    max_off_targets: int = 10,
) -> SpecificityResult:
    """Check primer pair specificity via local BLAST+.

    Runs both primers against the reference genome and identifies
    potential off-target amplicons where both primers bind in the
    correct orientation within a reasonable distance.

    Args:
        pair: Primer pair to check
        organism: Organism for database selection
        database: Explicit BLAST database path (overrides organism lookup)
        max_off_targets: Maximum off-targets to report

    Returns:
        SpecificityResult with hits and specificity score
    """
    logger.info(
        "checking_specificity",
        forward=pair.forward.sequence[:15] + "...",
        reverse=pair.reverse.sequence[:15] + "...",
        organism=organism,
    )

    # Find database
    if database is None:
        try:
            database = find_blast_db(organism)
        except BlastError:
            logger.warning(
                "blast_db_not_found",
                organism=organism,
                msg="Specificity not checked — no BLAST database available",
            )
            return SpecificityResult(
                forward_hits=[],
                reverse_hits=[],
                potential_amplicons=[],
                off_target_count=0,
                is_specific=False,
                specificity_score=0.0,
                checked=False,  # honest: BLAST never ran
            )

    # Run BLAST for both primers
    query_seqs = {
        "forward": pair.forward.sequence,
        "reverse": pair.reverse.sequence,
    }

    try:
        blast_results = await run_blastn(query_seqs, database)
    except BlastError as e:
        logger.warning("blast_failed", error=str(e), msg="Specificity not checked")
        return SpecificityResult(
            forward_hits=[],
            reverse_hits=[],
            potential_amplicons=[],
            off_target_count=0,
            is_specific=False,
            specificity_score=0.0,
            checked=False,  # honest: BLAST failed, nothing was validated
        )

    fwd_hits = blast_results.get("forward", [])
    rev_hits = blast_results.get("reverse", [])

    # Find potential amplicons
    amplicons = _find_potential_amplicons(fwd_hits, rev_hits, pair.product_size)

    # Calculate specificity score
    off_targets = [a for a in amplicons if not a.is_intended_target]
    off_target_count = len(off_targets)

    if off_target_count == 0:
        score = 100.0
    elif off_target_count <= 2:
        score = 80.0 - (off_target_count * 10)
    elif off_target_count <= 5:
        score = 50.0 - (off_target_count * 5)
    else:
        score = max(0.0, 20.0 - off_target_count)

    is_specific = off_target_count == 0

    logger.info(
        "specificity_checked",
        fwd_hits=len(fwd_hits),
        rev_hits=len(rev_hits),
        off_targets=off_target_count,
        score=score,
    )

    return SpecificityResult(
        forward_hits=fwd_hits[:50],
        reverse_hits=rev_hits[:50],
        potential_amplicons=amplicons[:max_off_targets],
        off_target_count=off_target_count,
        is_specific=is_specific,
        specificity_score=score,
    )


def _find_potential_amplicons(
    fwd_hits: list[BlastHit],
    rev_hits: list[BlastHit],
    expected_size: int,
) -> list[PotentialAmplicon]:
    """Find potential amplicons from BLAST hits.

    An amplicon requires:
    1. Forward and reverse hits on the SAME subject sequence
    2. Correct orientation (forward on plus strand, reverse on minus or vice versa)
    3. Distance between hits within MAX_AMPLICON_SIZE

    Args:
        fwd_hits: Forward primer BLAST hits
        rev_hits: Reverse primer BLAST hits
        expected_size: Expected amplicon size for identifying intended target

    Returns:
        List of potential amplicons sorted by predicted size
    """
    # Group hits by subject
    fwd_by_subject: dict[str, list[BlastHit]] = {}
    for hit in fwd_hits:
        fwd_by_subject.setdefault(hit.subject_id, []).append(hit)

    rev_by_subject: dict[str, list[BlastHit]] = {}
    for hit in rev_hits:
        rev_by_subject.setdefault(hit.subject_id, []).append(hit)

    amplicons = []
    common_subjects = set(fwd_by_subject.keys()) & set(rev_by_subject.keys())

    for subject_id in common_subjects:
        for fwd_hit in fwd_by_subject[subject_id]:
            for rev_hit in rev_by_subject[subject_id]:
                amplicon = _check_amplicon_pair(fwd_hit, rev_hit, expected_size)
                if amplicon:
                    amplicons.append(amplicon)

    # Sort by how close to expected size
    amplicons.sort(key=lambda a: abs(a.predicted_size - expected_size))

    # Mark the closest-to-expected as intended target
    if amplicons:
        best = amplicons[0]
        size_diff = abs(best.predicted_size - expected_size)
        if size_diff < expected_size * 0.3:  # Within 30% of expected
            best.is_intended_target = True

    return amplicons


def _check_amplicon_pair(
    fwd_hit: BlastHit,
    rev_hit: BlastHit,
    expected_size: int,
) -> PotentialAmplicon | None:
    """Check if a pair of BLAST hits could form an amplicon.

    For a valid PCR amplicon:
    - Forward primer binds on the plus strand (5'→3')
    - Reverse primer binds on the minus strand (3'→5')
    - The reverse hit's subject position is downstream of the forward hit
    """
    # Check orientation: forward on plus, reverse on minus
    fwd_plus = fwd_hit.subject_strand == "plus"
    rev_minus = rev_hit.subject_strand == "minus"

    fwd_minus = fwd_hit.subject_strand == "minus"
    rev_plus = rev_hit.subject_strand == "plus"

    if fwd_plus and rev_minus:
        # Standard orientation
        fwd_pos = min(fwd_hit.subject_start, fwd_hit.subject_end)
        rev_pos = max(rev_hit.subject_start, rev_hit.subject_end)
        if rev_pos > fwd_pos:
            size = rev_pos - fwd_pos + 1
            if 0 < size <= MAX_AMPLICON_SIZE:
                return PotentialAmplicon(
                    forward_hit=fwd_hit,
                    reverse_hit=rev_hit,
                    subject_id=fwd_hit.subject_id,
                    predicted_size=size,
                    is_intended_target=False,
                )

    elif fwd_minus and rev_plus:
        # Reverse complement orientation
        rev_pos = min(rev_hit.subject_start, rev_hit.subject_end)
        fwd_pos = max(fwd_hit.subject_start, fwd_hit.subject_end)
        if fwd_pos > rev_pos:
            size = fwd_pos - rev_pos + 1
            if 0 < size <= MAX_AMPLICON_SIZE:
                return PotentialAmplicon(
                    forward_hit=fwd_hit,
                    reverse_hit=rev_hit,
                    subject_id=fwd_hit.subject_id,
                    predicted_size=size,
                    is_intended_target=False,
                )

    return None
