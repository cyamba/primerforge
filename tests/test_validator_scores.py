"""Absolute-score tests for the validator.

Guards two scoring bugs: (M1) a perfect non-RT-PCR pair could never reach 100
because the exon_junction weight was in the denominator but never scored; and
(M2) specificity that was never actually run was credited as a perfect 100.
"""

from primerforge.core.validator import validate_and_rank
from primerforge.models.blast import SpecificityResult, ThermoResult
from primerforge.models.primer import DesignMode, Oligo, OligoType, PrimerPair


def _pair(size: int = 200) -> PrimerPair:
    o = lambda t: Oligo(sequence="ACGTACGTACGTACGTACGT", oligo_type=t,
                        start=0, length=20, tm=60.0, gc_percent=50.0)
    return PrimerPair(forward=o(OligoType.FORWARD), reverse=o(OligoType.REVERSE),
                      product_size=size)


def _ideal_thermo() -> ThermoResult:
    return ThermoResult(
        forward_tm=60.0, reverse_tm=60.0, tm_difference=0.0,
        forward_gc=50.0, reverse_gc=50.0,
        forward_hairpin_tm=0.0, reverse_hairpin_tm=0.0, pair_dimer_tm=-5.0,
        forward_self_dimer_tm=-5.0, reverse_self_dimer_tm=-5.0, thermo_score=100.0,
    )


def test_perfect_standard_pair_reaches_100():
    # M1: with specificity excluded (not checked), every scored criterion passes,
    # so the normalized weighted score must be exactly 100.
    results = validate_and_rank(
        [_pair()], [_ideal_thermo()], [None],
        DesignMode.STANDARD, target_product_size=200,
    )
    assert results[0].overall_score == 100.0


def test_perfect_qpcr_pair_reaches_100():
    results = validate_and_rank(
        [_pair()], [_ideal_thermo()], [None],
        DesignMode.QPCR, target_product_size=200,
    )
    assert results[0].overall_score == 100.0


def test_not_checked_specificity_is_excluded_not_perfect():
    # M2: the specificity verdict is present but weightless and labeled honestly.
    result = validate_and_rank(
        [_pair()], [_ideal_thermo()], [None],
        DesignMode.STANDARD, target_product_size=200,
    )[0]
    spec = next(v for v in result.verdicts if v.criterion == "specificity")
    assert spec.value == "not checked"
    assert spec.weight == 0.0


def test_failed_specificity_scores_below_not_checked():
    # M2: a real failing specificity must drag the score DOWN, whereas a
    # not-checked one is simply excluded (redistributed) — so checked-bad < not-checked.
    pair, thermo = _pair(), _ideal_thermo()
    not_checked = validate_and_rank(
        [pair], [thermo], [None], DesignMode.STANDARD, target_product_size=200,
    )[0].overall_score

    bad_spec = SpecificityResult(
        off_target_count=5, is_specific=False, specificity_score=10.0, checked=True,
    )
    checked_bad = validate_and_rank(
        [pair], [thermo], [bad_spec], DesignMode.STANDARD, target_product_size=200,
    )[0]

    assert not_checked == 100.0
    assert checked_bad.overall_score < not_checked
    assert checked_bad.passed is False  # specificity is a critical criterion
