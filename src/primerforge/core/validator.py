"""Multi-criteria primer pair validation, scoring, and ranking."""

import structlog

from primerforge.models.blast import (
    QualityVerdict,
    SpecificityResult,
    ThermoResult,
    ValidationResult,
)
from primerforge.models.primer import DesignMode, PrimerPair

logger = structlog.get_logger()

DEFAULT_WEIGHTS = {
    "specificity": 0.30,
    "tm_range": 0.15,
    "tm_difference": 0.10,
    "gc_content": 0.10,
    "product_size": 0.05,
    "hairpin": 0.10,
    "self_dimer": 0.08,
    "cross_dimer": 0.07,
    "exon_junction": 0.05,
}


def validate_and_rank(
    pairs: list[PrimerPair],
    thermo_results: list[ThermoResult],
    specificity_results: list[SpecificityResult | None],
    mode: DesignMode = DesignMode.STANDARD,
    target_product_size: int = 200,
    weights: dict[str, float] | None = None,
) -> list[ValidationResult]:
    """Validate and rank primer pairs by quality score.

    Args:
        pairs: Designed primer pairs
        thermo_results: Thermodynamic analysis per pair
        specificity_results: BLAST specificity per pair (None if skipped)
        mode: Design mode (affects weight of exon junction criterion)
        target_product_size: Ideal product size for scoring
        weights: Custom scoring weights (overrides defaults)

    Returns:
        List of ValidationResult sorted by score (best first)
    """
    # Copy so we never mutate a caller-supplied dict, then apply mode adjustments.
    raw_weights = dict(weights) if weights is not None else dict(DEFAULT_WEIGHTS)

    if mode == DesignMode.RT_PCR:
        raw_weights["exon_junction"] = 0.15
        raw_weights["specificity"] = 0.25
    elif mode == DesignMode.QPCR:
        raw_weights["tm_range"] = 0.20
        raw_weights["product_size"] = 0.10
    elif mode == DesignMode.SNP_AWARE:
        raw_weights["specificity"] = 0.35

    results = []
    for i, (pair, thermo) in enumerate(zip(pairs, thermo_results)):
        spec = specificity_results[i] if i < len(specificity_results) else None
        spec_checked = spec is not None and spec.checked
        verdicts = _evaluate_criteria(pair, thermo, spec, mode, target_product_size)

        # Normalize over ONLY the criteria actually evaluated for this pair, so a
        # perfect pair reaches 100 in every mode (not just RT-PCR), and a criterion
        # that wasn't measured (specificity not checked) is excluded — its weight is
        # redistributed rather than counted as a free 100.
        def _excluded(v):
            return v.criterion == "specificity" and not spec_checked

        scored = [v for v in verdicts if not _excluded(v)]
        subset_sum = sum(raw_weights.get(v.criterion, 0.05) for v in scored) or 1.0

        overall = 0.0
        for v in verdicts:
            if _excluded(v):
                v.weight = 0.0
                continue
            w = raw_weights.get(v.criterion, 0.05) / subset_sum
            v.weight = round(w, 4)
            criterion_score = 100.0 if v.passed else _partial_score(v)
            overall += w * criterion_score
        overall = round(min(100.0, max(0.0, overall)), 1)

        critical_failures = [
            v for v in verdicts
            if not v.passed and v.criterion in ("specificity", "tm_range") and not _excluded(v)
        ]
        passed = len(critical_failures) == 0

        warnings = []
        for v in verdicts:
            if _excluded(v):
                warnings.append("specificity: not checked (no BLAST database / skipped)")
            elif not v.passed:
                warnings.append(f"{v.criterion}: {v.value} (expected {v.threshold})")

        results.append(ValidationResult(
            pair_index=i,
            overall_score=overall,
            rank=0,
            verdicts=verdicts,
            specificity=spec,
            thermodynamics=thermo,
            passed=passed,
            warnings=warnings,
        ))

    results.sort(key=lambda r: r.overall_score, reverse=True)
    for rank, result in enumerate(results, 1):
        result.rank = rank

    logger.info(
        "validation_complete",
        total=len(results),
        passed=sum(1 for r in results if r.passed),
        best_score=results[0].overall_score if results else 0,
    )

    return results


def _evaluate_criteria(
    pair: PrimerPair,
    thermo: ThermoResult,
    spec: SpecificityResult | None,
    mode: DesignMode,
    target_product_size: int,
) -> list[QualityVerdict]:
    """Evaluate all quality criteria for a primer pair."""
    verdicts = []

    # 1. Specificity (only scored when BLAST actually ran; see validate_and_rank)
    if spec is not None and spec.checked:
        verdicts.append(QualityVerdict(
            criterion="specificity",
            passed=spec.is_specific,
            value=spec.specificity_score,
            threshold="100 (no off-targets)",
            weight=DEFAULT_WEIGHTS["specificity"],
        ))
    else:
        # Skipped (spec is None) or BLAST unavailable (checked=False). Honest
        # "not checked" — excluded from the score, not a passed 100.
        verdicts.append(QualityVerdict(
            criterion="specificity",
            passed=False,
            value="not checked",
            threshold="BLAST not run",
            weight=0.0,
        ))

    # 2. Tm range
    avg_tm = (thermo.forward_tm + thermo.reverse_tm) / 2
    verdicts.append(QualityVerdict(
        criterion="tm_range",
        passed=57.0 <= avg_tm <= 63.0,
        value=round(avg_tm, 1),
        threshold="57-63°C",
        weight=DEFAULT_WEIGHTS["tm_range"],
    ))

    # 3. Tm difference
    verdicts.append(QualityVerdict(
        criterion="tm_difference",
        passed=thermo.tm_difference <= 3.0,
        value=round(thermo.tm_difference, 1),
        threshold="<=3.0°C",
        weight=DEFAULT_WEIGHTS["tm_difference"],
    ))

    # 4. GC content
    avg_gc = (thermo.forward_gc + thermo.reverse_gc) / 2
    verdicts.append(QualityVerdict(
        criterion="gc_content",
        passed=35.0 <= avg_gc <= 65.0,
        value=round(avg_gc, 1),
        threshold="35-65%",
        weight=DEFAULT_WEIGHTS["gc_content"],
    ))

    # 5. Product size
    size_diff = abs(pair.product_size - target_product_size)
    size_ok = size_diff < target_product_size * 0.3
    verdicts.append(QualityVerdict(
        criterion="product_size",
        passed=size_ok,
        value=pair.product_size,
        threshold=f"~{target_product_size} bp",
        weight=DEFAULT_WEIGHTS["product_size"],
    ))

    # 6. Hairpin
    max_hairpin = max(thermo.forward_hairpin_tm, thermo.reverse_hairpin_tm)
    verdicts.append(QualityVerdict(
        criterion="hairpin",
        passed=max_hairpin < 47.0,
        value=round(max_hairpin, 1),
        threshold="<47°C",
        weight=DEFAULT_WEIGHTS["hairpin"],
    ))

    # 7. Self-dimer
    max_self = max(thermo.forward_self_dimer_tm, thermo.reverse_self_dimer_tm)
    verdicts.append(QualityVerdict(
        criterion="self_dimer",
        passed=max_self < 47.0,
        value=round(max_self, 1),
        threshold="<47°C",
        weight=DEFAULT_WEIGHTS["self_dimer"],
    ))

    # 8. Cross-dimer
    verdicts.append(QualityVerdict(
        criterion="cross_dimer",
        passed=thermo.pair_dimer_tm < 47.0,
        value=round(thermo.pair_dimer_tm, 1),
        threshold="<47°C",
        weight=DEFAULT_WEIGHTS["cross_dimer"],
    ))

    # 9. Exon junction (only for RT-PCR)
    if mode == DesignMode.RT_PCR:
        verdicts.append(QualityVerdict(
            criterion="exon_junction",
            passed=pair.spans_exon_junction,
            value="yes" if pair.spans_exon_junction else "no",
            threshold="must span junction",
            weight=DEFAULT_WEIGHTS["exon_junction"],
        ))

    return verdicts


def _partial_score(verdict: QualityVerdict) -> float:
    """Calculate partial score for a failed criterion (0-80 range)."""
    if isinstance(verdict.value, str):
        return 0.0

    val = float(verdict.value)

    if verdict.criterion == "tm_range":
        if 55.0 <= val <= 65.0:
            return 60.0
        elif 50.0 <= val <= 70.0:
            return 30.0
        return 0.0
    elif verdict.criterion == "tm_difference":
        return 50.0 if val <= 5.0 else 20.0
    elif verdict.criterion == "gc_content":
        return 50.0 if 30.0 <= val <= 70.0 else 20.0
    elif verdict.criterion in ("hairpin", "self_dimer", "cross_dimer"):
        return 40.0 if val < 55.0 else 10.0
    elif verdict.criterion == "specificity":
        return val * 0.8

    return 30.0
