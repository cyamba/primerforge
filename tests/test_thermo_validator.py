"""Tests for thermodynamics and validation modules."""

import pytest
from primerforge.core.thermodynamics import analyze_thermodynamics
from primerforge.core.validator import validate_and_rank
from primerforge.models.primer import DesignMode, Oligo, OligoType, PrimerPair


def _make_pair(fwd: str, rev: str, size: int = 200) -> PrimerPair:
    gc_f = sum(1 for c in fwd.upper() if c in "GC") / len(fwd) * 100
    gc_r = sum(1 for c in rev.upper() if c in "GC") / len(rev) * 100
    return PrimerPair(
        forward=Oligo(sequence=fwd, oligo_type=OligoType.FORWARD, start=0, length=len(fwd), tm=60.0, gc_percent=gc_f),
        reverse=Oligo(sequence=rev, oligo_type=OligoType.REVERSE, start=size, length=len(rev), tm=60.0, gc_percent=gc_r),
        product_size=size,
    )


def test_thermo_analysis_basic():
    pair = _make_pair("ATGCGATCGATCGATCGATC", "GCTAGCTAGCTAGCTAGCTA")
    result = analyze_thermodynamics(pair)
    assert result.forward_tm > 0
    assert result.reverse_tm > 0
    assert result.tm_difference >= 0
    assert 0 <= result.thermo_score <= 100


def test_thermo_gc_content():
    pair = _make_pair("GCGCGCGCGCGCGCGCGCGC", "ATATATATATATATATATATAT")
    result = analyze_thermodynamics(pair)
    assert result.forward_gc == pytest.approx(100.0, abs=0.1)
    assert result.reverse_gc == pytest.approx(0.0, abs=0.1)


def test_validator_ranking():
    pairs = [
        _make_pair("ATGCGATCGATCGATCGATC", "GCTAGCTAGCTAGCTAGCTA", 200),
        _make_pair("GCGCGCGCGCGCGCGCGCGC", "ATATATATATATATATATATAT", 200),
    ]
    thermos = [analyze_thermodynamics(p) for p in pairs]
    results = validate_and_rank(pairs, thermos, [None, None], DesignMode.STANDARD)
    assert len(results) == 2
    assert results[0].rank == 1
    assert results[1].rank == 2
    assert results[0].overall_score >= results[1].overall_score


def test_validator_verdicts():
    pair = _make_pair("ATGCGATCGATCGATCGATC", "GCTAGCTAGCTAGCTAGCTA")
    thermo = analyze_thermodynamics(pair)
    results = validate_and_rank([pair], [thermo], [None])
    assert len(results) == 1
    result = results[0]
    criteria = {v.criterion for v in result.verdicts}
    assert "tm_range" in criteria
    assert "gc_content" in criteria
    assert "specificity" in criteria


def test_validator_exon_junction_in_rtpcr():
    pair = _make_pair("ATGCGATCGATCGATCGATC", "GCTAGCTAGCTAGCTAGCTA")
    pair.spans_exon_junction = True
    thermo = analyze_thermodynamics(pair)
    results = validate_and_rank([pair], [thermo], [None], DesignMode.RT_PCR)
    criteria = {v.criterion for v in results[0].verdicts}
    assert "exon_junction" in criteria
