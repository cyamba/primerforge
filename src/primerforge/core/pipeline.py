"""Full pipeline orchestrator: gene -> validated, ranked primer pairs."""

import structlog

from primerforge.core.gene_resolver import resolve_gene
from primerforge.core.primer_designer import design_primers
from primerforge.core.snp_fetcher import fetch_and_mask
from primerforge.core.specificity import check_specificity
from primerforge.core.thermodynamics import analyze_thermodynamics
from primerforge.core.validator import validate_and_rank
from primerforge.exceptions import PrimerForgeError
from primerforge.models.blast import PipelineResult
from primerforge.models.config import settings
from primerforge.models.primer import DesignMode, DesignRequest

logger = structlog.get_logger()


async def design_and_validate(
    gene: str,
    organism: str | None = None,
    mode: DesignMode = DesignMode.STANDARD,
    product_size_range: tuple[int, int] | None = None,
    tm_range: tuple[float, float, float] | None = None,
    num_return: int = 5,
    skip_specificity: bool = False,
    transcript_variant: str | None = None,
) -> PipelineResult:
    """Full pipeline: gene name -> validated, ranked primer pairs.

    Args:
        gene: Gene symbol, NCBI Gene ID, or RefSeq accession
        organism: Organism name (default from settings)
        mode: Design mode (standard, qpcr, rt_pcr, snp_aware)
        product_size_range: Amplicon size range (min, max)
        tm_range: Melting temperature (min, opt, max)
        num_return: Number of primer pairs to return
        skip_specificity: Skip BLAST specificity check
        transcript_variant: Specific transcript accession

    Returns:
        PipelineResult with ranked, validated primer pairs
    """
    if organism is None:
        organism = settings.default_organism

    logger.info("pipeline_start", gene=gene, organism=organism, mode=mode.value)
    warnings = []

    # Step 1: Resolve gene
    try:
        gene_result = await resolve_gene(gene, organism, transcript_variant)
    except PrimerForgeError:
        raise
    except Exception as e:
        raise PrimerForgeError(f"Gene resolution failed: {e}") from e

    # Step 2: SNP masking
    masked_sequence = None
    snps_masked = 0
    if mode in (DesignMode.SNP_AWARE, DesignMode.QPCR):
        try:
            mask_result = await fetch_and_mask(
                sequence=gene_result.sequence,
                accession=gene_result.transcript.accession,
            )
            masked_sequence = mask_result.masked_sequence
            snps_masked = len(mask_result.masked_positions)
            if mask_result.warning:
                warnings.append(mask_result.warning)
        except Exception as e:
            warnings.append(f"SNP masking failed: {e}")
            logger.warning("snp_masking_failed", error=str(e))

    # Step 3: Design primers
    if product_size_range is None:
        product_size_range = (settings.default_product_size_min, settings.default_product_size_max)
    if tm_range is None:
        tm_range = (settings.default_tm_min, settings.default_tm_opt, settings.default_tm_max)

    design_request = DesignRequest(
        sequence=gene_result.sequence,
        mode=mode,
        product_size_range=product_size_range,
        tm_range=tm_range,
        num_return=num_return,
        masked_sequence=masked_sequence,
        exon_junctions=gene_result.exon_junction_positions,
        pick_probe=(mode == DesignMode.QPCR),
    )
    design_result = design_primers(design_request)
    warnings.extend(design_result.warnings)

    # Step 4: Thermodynamic analysis
    thermo_results = [analyze_thermodynamics(pair) for pair in design_result.pairs]

    # Step 5: Specificity checking
    specificity_results = []
    if not skip_specificity:
        for pair in design_result.pairs:
            try:
                spec = await check_specificity(pair, organism)
                specificity_results.append(spec)
            except Exception as e:
                warnings.append(f"Specificity check failed: {e}")
                specificity_results.append(None)
    else:
        specificity_results = [None] * len(design_result.pairs)
        warnings.append("Specificity check skipped")

    # Step 6: Validate and rank
    target_size = (product_size_range[0] + product_size_range[1]) // 2
    validated = validate_and_rank(
        pairs=design_result.pairs,
        thermo_results=thermo_results,
        specificity_results=specificity_results,
        mode=mode,
        target_product_size=target_size,
    )

    # Build export data
    primer_pairs_export = []
    for i, pair in enumerate(design_result.pairs):
        entry = {
            "rank": next((v.rank for v in validated if v.pair_index == i), i + 1),
            "forward_sequence": pair.forward.sequence,
            "forward_tm": round(pair.forward.tm, 1),
            "forward_gc": round(pair.forward.gc_percent, 1),
            "forward_start": pair.forward.start,
            "forward_length": pair.forward.length,
            "reverse_sequence": pair.reverse.sequence,
            "reverse_tm": round(pair.reverse.tm, 1),
            "reverse_gc": round(pair.reverse.gc_percent, 1),
            "reverse_start": pair.reverse.start,
            "reverse_length": pair.reverse.length,
            "product_size": pair.product_size,
            "spans_exon_junction": pair.spans_exon_junction,
        }
        if pair.probe:
            entry["probe_sequence"] = pair.probe.sequence
            entry["probe_tm"] = round(pair.probe.tm, 1)
            entry["probe_gc"] = round(pair.probe.gc_percent, 1)
        primer_pairs_export.append(entry)
    primer_pairs_export.sort(key=lambda x: x["rank"])

    logger.info(
        "pipeline_complete",
        gene=gene_result.symbol,
        pairs=len(validated),
        best_score=validated[0].overall_score if validated else 0,
    )

    return PipelineResult(
        gene_symbol=gene_result.symbol,
        gene_id=gene_result.gene_id,
        organism=gene_result.organism,
        transcript_accession=gene_result.transcript.accession,
        mode=mode.value,
        validated_pairs=validated,
        primer_pairs=primer_pairs_export,
        snps_masked=snps_masked,
        warnings=warnings,
    )
