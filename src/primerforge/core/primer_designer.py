"""Primer3-py wrapper with mode-specific parameter profiles."""

import structlog

from primerforge.exceptions import DesignError
from primerforge.models.config import settings
from primerforge.models.primer import (
    DesignMode,
    DesignRequest,
    DesignResult,
    Oligo,
    OligoType,
    PrimerPair,
)

logger = structlog.get_logger()

try:
    import primer3
except ImportError:
    primer3 = None
    logger.warning("primer3_not_installed", msg="Install primer3-py: pip install primer3-py")


def design_primers(request: DesignRequest) -> DesignResult:
    """Design primer pairs using Primer3.

    Args:
        request: DesignRequest with template sequence and parameters

    Returns:
        DesignResult with ranked primer pairs

    Raises:
        DesignError: If Primer3 fails or no primers found
    """
    if primer3 is None:
        raise DesignError("primer3-py is not installed. Run: pip install primer3-py")

    logger.info(
        "designing_primers",
        mode=request.mode.value,
        template_length=len(request.sequence),
        product_range=request.product_size_range,
    )

    # Build Primer3 parameters based on mode
    seq_args = _build_seq_args(request)
    global_args = _build_global_args(request)

    # Run Primer3
    try:
        result = primer3.bindings.design_primers(
            seq_args=seq_args,
            global_args=global_args,
        )
    except Exception as e:
        raise DesignError(f"Primer3 design failed: {e}") from e

    # Parse Primer3 output
    pairs = _parse_primer3_result(result, request)

    if not pairs:
        # Check for explanation
        explain = result.get("PRIMER_PAIR_EXPLAIN", "No suitable primers found")
        raise DesignError(f"No primer pairs found. Primer3 report: {explain}")

    warnings = []
    left_explain = result.get("PRIMER_LEFT_EXPLAIN", "")
    if left_explain:
        warnings.append(f"Left primer stats: {left_explain}")
    right_explain = result.get("PRIMER_RIGHT_EXPLAIN", "")
    if right_explain:
        warnings.append(f"Right primer stats: {right_explain}")

    logger.info("primers_designed", pairs=len(pairs), mode=request.mode.value)

    return DesignResult(
        pairs=pairs,
        mode=request.mode,
        template_length=len(request.sequence),
        warnings=warnings,
    )


def _build_seq_args(request: DesignRequest) -> dict:
    """Build Primer3 SEQUENCE_* arguments."""
    # Use masked sequence for SNP-aware mode
    template = request.masked_sequence or request.sequence

    seq_args = {
        "SEQUENCE_ID": "primerforge_design",
        "SEQUENCE_TEMPLATE": template,
    }

    if request.included_region:
        seq_args["SEQUENCE_INCLUDED_REGION"] = list(request.included_region)

    if request.excluded_regions:
        seq_args["SEQUENCE_EXCLUDED_REGION"] = [
            list(r) for r in request.excluded_regions
        ]

    # For RT-PCR mode: set target to span exon junctions
    if request.mode == DesignMode.RT_PCR and request.exon_junctions:
        # Target the first exon junction ± small region
        junction = request.exon_junctions[0]
        # Ensure the amplicon spans this junction
        target_start = max(0, junction - 20)
        target_length = 40
        seq_args["SEQUENCE_TARGET"] = [target_start, target_length]

        # If multiple junctions, try to overlap at least one
        if len(request.exon_junctions) > 1:
            overlap_targets = []
            for j in request.exon_junctions:
                if 0 < j < len(template):
                    overlap_targets.append([max(0, j - 10), 20])
            if overlap_targets:
                seq_args["SEQUENCE_OVERLAP_JUNCTION_LIST"] = request.exon_junctions

    return seq_args


def _build_global_args(request: DesignRequest) -> dict:
    """Build Primer3 PRIMER_* global arguments."""
    tm_min, tm_opt, tm_max = request.tm_range
    gc_min, gc_max = request.gc_range
    size_min, size_opt, size_max = request.primer_size_range
    prod_min, prod_max = request.product_size_range

    global_args = {
        # Primer size
        "PRIMER_MIN_SIZE": size_min,
        "PRIMER_OPT_SIZE": size_opt,
        "PRIMER_MAX_SIZE": size_max,
        # Tm
        "PRIMER_MIN_TM": tm_min,
        "PRIMER_OPT_TM": tm_opt,
        "PRIMER_MAX_TM": tm_max,
        # GC
        "PRIMER_MIN_GC": gc_min,
        "PRIMER_MAX_GC": gc_max,
        # Product size
        "PRIMER_PRODUCT_SIZE_RANGE": [[prod_min, prod_max]],
        # Quality filters
        "PRIMER_MAX_POLY_X": settings.default_max_poly_x,
        "PRIMER_MAX_NS_ACCEPTED": settings.default_max_ns,
        "PRIMER_MAX_SELF_ANY_TH": 47.0,
        "PRIMER_MAX_SELF_END_TH": 47.0,
        "PRIMER_PAIR_MAX_COMPL_ANY_TH": 47.0,
        "PRIMER_PAIR_MAX_COMPL_END_TH": 47.0,
        "PRIMER_MAX_HAIRPIN_TH": 47.0,
        # Thermodynamic parameters
        "PRIMER_TM_FORMULA": 1,  # SantaLucia 1998
        "PRIMER_SALT_CORRECTIONS": 1,  # SantaLucia
        "PRIMER_SALT_MONOVALENT": 50.0,
        "PRIMER_SALT_DIVALENT": 1.5,
        "PRIMER_DNTP_CONC": 0.6,
        "PRIMER_DNA_CONC": 250.0,
        # Return count
        "PRIMER_NUM_RETURN": request.num_return,
    }

    # Mode-specific overrides
    if request.mode == DesignMode.QPCR or request.pick_probe:
        global_args.update({
            "PRIMER_PICK_INTERNAL_OLIGO": 1,
            "PRIMER_INTERNAL_MIN_SIZE": 18,
            "PRIMER_INTERNAL_OPT_SIZE": 22,
            "PRIMER_INTERNAL_MAX_SIZE": 30,
            "PRIMER_INTERNAL_MIN_TM": 65.0,
            "PRIMER_INTERNAL_OPT_TM": 68.0,
            "PRIMER_INTERNAL_MAX_TM": 72.0,
            "PRIMER_INTERNAL_MIN_GC": 30.0,
            "PRIMER_INTERNAL_MAX_GC": 70.0,
            "PRIMER_INTERNAL_MAX_SELF_ANY_TH": 47.0,
            "PRIMER_INTERNAL_MAX_SELF_END_TH": 47.0,
            "PRIMER_INTERNAL_MAX_HAIRPIN_TH": 47.0,
        })
    else:
        global_args["PRIMER_PICK_INTERNAL_OLIGO"] = 0

    if request.mode == DesignMode.SNP_AWARE:
        # Stricter: don't allow any N in primers (SNP-masked positions)
        global_args["PRIMER_MAX_NS_ACCEPTED"] = 0

    return global_args


def _parse_primer3_result(result: dict, request: DesignRequest) -> list[PrimerPair]:
    """Parse Primer3 output into PrimerPair models."""
    num_returned = result.get("PRIMER_PAIR_NUM_RETURNED", 0)
    pairs = []

    for i in range(num_returned):
        # Forward primer
        fwd_data = result.get(f"PRIMER_LEFT_{i}", None)
        fwd_seq = result.get(f"PRIMER_LEFT_{i}_SEQUENCE", "")
        if fwd_data is None or not fwd_seq:
            continue

        fwd_start, fwd_len = fwd_data
        forward = Oligo(
            sequence=fwd_seq,
            oligo_type=OligoType.FORWARD,
            start=fwd_start,
            length=fwd_len,
            tm=result.get(f"PRIMER_LEFT_{i}_TM", 0.0),
            gc_percent=result.get(f"PRIMER_LEFT_{i}_GC_PERCENT", 0.0),
            self_any_th=result.get(f"PRIMER_LEFT_{i}_SELF_ANY_TH", 0.0),
            self_end_th=result.get(f"PRIMER_LEFT_{i}_SELF_END_TH", 0.0),
            hairpin_th=result.get(f"PRIMER_LEFT_{i}_HAIRPIN_TH", 0.0),
            end_stability=result.get(f"PRIMER_LEFT_{i}_END_STABILITY", 0.0),
        )

        # Reverse primer
        rev_data = result.get(f"PRIMER_RIGHT_{i}", None)
        rev_seq = result.get(f"PRIMER_RIGHT_{i}_SEQUENCE", "")
        if rev_data is None or not rev_seq:
            continue

        rev_start, rev_len = rev_data
        reverse = Oligo(
            sequence=rev_seq,
            oligo_type=OligoType.REVERSE,
            start=rev_start,
            length=rev_len,
            tm=result.get(f"PRIMER_RIGHT_{i}_TM", 0.0),
            gc_percent=result.get(f"PRIMER_RIGHT_{i}_GC_PERCENT", 0.0),
            self_any_th=result.get(f"PRIMER_RIGHT_{i}_SELF_ANY_TH", 0.0),
            self_end_th=result.get(f"PRIMER_RIGHT_{i}_SELF_END_TH", 0.0),
            hairpin_th=result.get(f"PRIMER_RIGHT_{i}_HAIRPIN_TH", 0.0),
            end_stability=result.get(f"PRIMER_RIGHT_{i}_END_STABILITY", 0.0),
        )

        # Probe (if qPCR mode)
        probe = None
        if request.pick_probe:
            int_data = result.get(f"PRIMER_INTERNAL_{i}", None)
            int_seq = result.get(f"PRIMER_INTERNAL_{i}_SEQUENCE", "")
            if int_data and int_seq:
                int_start, int_len = int_data
                probe = Oligo(
                    sequence=int_seq,
                    oligo_type=OligoType.PROBE,
                    start=int_start,
                    length=int_len,
                    tm=result.get(f"PRIMER_INTERNAL_{i}_TM", 0.0),
                    gc_percent=result.get(f"PRIMER_INTERNAL_{i}_GC_PERCENT", 0.0),
                    self_any_th=result.get(f"PRIMER_INTERNAL_{i}_SELF_ANY_TH", 0.0),
                    self_end_th=result.get(f"PRIMER_INTERNAL_{i}_SELF_END_TH", 0.0),
                    hairpin_th=result.get(f"PRIMER_INTERNAL_{i}_HAIRPIN_TH", 0.0),
                    end_stability=0.0,
                )

        product_size = result.get(f"PRIMER_PAIR_{i}_PRODUCT_SIZE", 0)
        pair_any = result.get(f"PRIMER_PAIR_{i}_COMPL_ANY_TH", 0.0)
        pair_end = result.get(f"PRIMER_PAIR_{i}_COMPL_END_TH", 0.0)

        # Check if amplicon spans exon junctions
        amplicon_start = fwd_start
        amplicon_end = rev_start + 1  # rev_start is rightmost position
        spans_junction = False
        junctions_in_amplicon = []

        for junction_pos in request.exon_junctions:
            if amplicon_start < junction_pos < amplicon_end:
                spans_junction = True
                junctions_in_amplicon.append(junction_pos)

        pairs.append(PrimerPair(
            forward=forward,
            reverse=reverse,
            probe=probe,
            product_size=product_size,
            pair_any_th=pair_any,
            pair_end_th=pair_end,
            spans_exon_junction=spans_junction,
            exon_junctions_spanned=junctions_in_amplicon,
        ))

    return pairs
