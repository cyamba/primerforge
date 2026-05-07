"""Comprehensive test suite for PrimerForge."""

import pytest
from primerforge.core.primer_designer import design_primers
from primerforge.core.snp_fetcher import mask_sequence
from primerforge.core.thermodynamics import analyze_thermodynamics, _calculate_thermo_score
from primerforge.models.gene import SNPInfo
from primerforge.models.primer import DesignMode, DesignRequest, Oligo, OligoType, PrimerPair
from primerforge.exceptions import DesignError

# Test sequences
REALISTIC_TEMPLATE = (
    "ATGGCTAGCTGGAATTCGATATCAAGCTTATCGATACCGTCGACCTCG"
    "AGGGGGGGCCCGGTACCCAGCTTTTGTTCCCTTTAGTGAGGGTTAATT"
    "GCGCGCTTGGCGTAATCATGGTCATAGCTGTTTCCTGTGTGAAATTGT"
    "TATCCGCTCACAATTCCACACAACATACGAGCCGGAAGCATAAAGTGTA"
    "AAGCCTGGGGTGCCTAATGAGTGAGCTAACTCACATTAATTGCGTTGC"
    "GCTCACTGCCCGCTTTCCAGTCGGGAAACCTGTCGTGCCAGCTGCATTA"
    "ATGAATCGGCCAACGCGCGGGGAGAGGCGGTTTGCGTATTGGGCGCTC"
    "TTCCGCTTCCTCGCTCACTGACTCGCTGCGCTCGGTCGTTCGGCTGCGG"
    "CGAGCGGTATCAGCTCACTCAAAGGCGGTAATACGGTTATCCACAGAATC"
)


def _make_pair(fwd: str, rev: str, product_size: int = 200) -> PrimerPair:
    fwd_gc = 100.0 * (fwd.count("G") + fwd.count("C")) / len(fwd)
    rev_gc = 100.0 * (rev.count("G") + rev.count("C")) / len(rev)
    return PrimerPair(
        forward=Oligo(sequence=fwd, oligo_type=OligoType.FORWARD,
                      start=0, length=len(fwd), tm=60.0, gc_percent=fwd_gc),
        reverse=Oligo(sequence=rev, oligo_type=OligoType.REVERSE,
                      start=product_size - 1, length=len(rev), tm=60.0, gc_percent=rev_gc),
        product_size=product_size,
    )


# ─── Primer Designer Tests ──────────────────────────────────────────────────

def test_standard_design():
    req = DesignRequest(sequence=REALISTIC_TEMPLATE, mode=DesignMode.STANDARD,
                        product_size_range=(100, 300), num_return=3)
    result = design_primers(req)
    assert len(result.pairs) > 0
    assert result.mode == DesignMode.STANDARD


def test_primer_properties():
    req = DesignRequest(sequence=REALISTIC_TEMPLATE, mode=DesignMode.STANDARD,
                        product_size_range=(100, 250), num_return=3)
    result = design_primers(req)
    for pair in result.pairs:
        assert 18 <= len(pair.forward.sequence) <= 25
        assert 18 <= len(pair.reverse.sequence) <= 25
        assert 50.0 <= pair.forward.tm <= 70.0
        assert 100 <= pair.product_size <= 250


def test_qpcr_mode():
    req = DesignRequest(sequence=REALISTIC_TEMPLATE, mode=DesignMode.QPCR, num_return=3)
    result = design_primers(req)
    assert result.mode == DesignMode.QPCR
    assert len(result.pairs) > 0


def test_snp_aware_avoids_masked():
    seq = list(REALISTIC_TEMPLATE)
    for i in range(50, 60):
        seq[i] = "N"
    masked = "".join(seq)
    req = DesignRequest(sequence=REALISTIC_TEMPLATE, mode=DesignMode.SNP_AWARE,
                        masked_sequence=masked, num_return=3)
    result = design_primers(req)
    for pair in result.pairs:
        assert "N" not in pair.forward.sequence
        assert "N" not in pair.reverse.sequence


def test_short_sequence_fails():
    req = DesignRequest(sequence="ATCGATCG", mode=DesignMode.STANDARD)
    with pytest.raises(DesignError):
        design_primers(req)


def test_auto_configure_qpcr():
    req = DesignRequest(sequence="A" * 500, mode=DesignMode.QPCR)
    assert req.pick_probe is True
    assert req.product_size_range == (70, 200)


def test_auto_configure_rtpcr():
    req = DesignRequest(sequence="A" * 500, mode=DesignMode.RT_PCR)
    assert req.product_size_range == (80, 250)


# ─── SNP Masking Tests ──────────────────────────────────────────────────────

def test_mask_single_snp():
    seq = "ATCGATCGATCGATCGATCG"
    snps = [SNPInfo(rsid="rs1", position=5, ref_allele="T", alt_alleles=["C"], maf=0.1)]
    result = mask_sequence(seq, snps)
    assert result.masked_sequence[5] == "N"
    assert len(result.masked_positions) == 1


def test_mask_multiple_snps():
    seq = "ATCGATCGATCGATCGATCG"
    snps = [
        SNPInfo(rsid="rs1", position=2, ref_allele="C", alt_alleles=["T"], maf=0.05),
        SNPInfo(rsid="rs2", position=10, ref_allele="T", alt_alleles=["A"], maf=0.02),
    ]
    result = mask_sequence(seq, snps)
    assert result.masked_sequence[2] == "N"
    assert result.masked_sequence[10] == "N"
    assert len(result.masked_positions) == 2


def test_mask_no_snps():
    seq = "ATCGATCGATCGATCGATCG"
    result = mask_sequence(seq, [])
    assert result.masked_sequence == seq.upper()


def test_mask_out_of_range():
    seq = "ATCG"
    snps = [SNPInfo(rsid="rs1", position=100, ref_allele="A", alt_alleles=["T"], maf=0.1)]
    result = mask_sequence(seq, snps)
    assert "N" not in result.masked_sequence


def test_mask_preserves_length():
    seq = "ATCGATCGATCGATCGATCG" * 10
    snps = [SNPInfo(rsid=f"rs{i}", position=i * 10, ref_allele="A",
                    alt_alleles=["T"], maf=0.05) for i in range(20)]
    result = mask_sequence(seq, snps)
    assert len(result.masked_sequence) == len(seq)


# ─── Thermodynamics Tests ───────────────────────────────────────────────────

def test_thermo_basic():
    pair = _make_pair("ATCGATCGATCGATCGATCG", "CGATCGATCGATCGATCGAT")
    result = analyze_thermodynamics(pair)
    assert result.forward_tm > 0
    assert result.reverse_tm > 0
    assert 0 <= result.thermo_score <= 100


def test_thermo_gc_rich():
    pair = _make_pair("GCGCGCGCGCGCGCGCGCGC", "CGCGCGCGCGCGCGCGCGCG")
    result = analyze_thermodynamics(pair)
    assert result.forward_tm > 55.0
    assert result.forward_gc > 90.0


def test_thermo_score_perfect():
    score = _calculate_thermo_score(
        fwd_tm=60.0, rev_tm=60.0, tm_diff=0.5,
        fwd_hairpin_tm=20.0, rev_hairpin_tm=20.0,
        fwd_self_dimer_tm=15.0, rev_self_dimer_tm=15.0,
        pair_dimer_tm=10.0, fwd_gc=50.0, rev_gc=50.0,
    )
    assert score >= 90.0


def test_thermo_score_poor_tm_diff():
    good = _calculate_thermo_score(
        fwd_tm=60.0, rev_tm=60.0, tm_diff=0.5,
        fwd_hairpin_tm=20.0, rev_hairpin_tm=20.0,
        fwd_self_dimer_tm=15.0, rev_self_dimer_tm=15.0,
        pair_dimer_tm=10.0, fwd_gc=50.0, rev_gc=50.0,
    )
    bad = _calculate_thermo_score(
        fwd_tm=60.0, rev_tm=55.0, tm_diff=5.0,
        fwd_hairpin_tm=20.0, rev_hairpin_tm=20.0,
        fwd_self_dimer_tm=15.0, rev_self_dimer_tm=15.0,
        pair_dimer_tm=10.0, fwd_gc=50.0, rev_gc=50.0,
    )
    assert good > bad


def test_thermo_score_range():
    for tm in [40.0, 50.0, 60.0, 70.0, 80.0]:
        score = _calculate_thermo_score(
            fwd_tm=tm, rev_tm=tm, tm_diff=0.0,
            fwd_hairpin_tm=0.0, rev_hairpin_tm=0.0,
            fwd_self_dimer_tm=0.0, rev_self_dimer_tm=0.0,
            pair_dimer_tm=0.0, fwd_gc=50.0, rev_gc=50.0,
        )
        assert 0 <= score <= 100


# ─── FastAPI Tests ───────────────────────────────────────────────────────────

def test_health_endpoint():
    from fastapi.testclient import TestClient
    from primerforge.api import app
    client = TestClient(app)
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"


def test_design_endpoint():
    from fastapi.testclient import TestClient
    from primerforge.api import app
    client = TestClient(app)
    resp = client.post("/api/v1/design-primers", json={
        "sequence": REALISTIC_TEMPLATE,
        "mode": "standard",
        "product_size_min": 100,
        "product_size_max": 300,
        "num_return": 3,
    })
    assert resp.status_code == 200
    data = resp.json()
    assert len(data["pairs"]) > 0


def test_thermo_endpoint():
    from fastapi.testclient import TestClient
    from primerforge.api import app
    client = TestClient(app)
    resp = client.post("/api/v1/analyze-thermo", json={
        "forward_sequence": "ATCGATCGATCGATCGATCG",
        "reverse_sequence": "CGATCGATCGATCGATCGAT",
    })
    assert resp.status_code == 200
    data = resp.json()
    assert "forward_tm" in data
    assert 0 <= data["thermo_score"] <= 100


def test_design_short_sequence_400():
    from fastapi.testclient import TestClient
    from primerforge.api import app
    client = TestClient(app)
    resp = client.post("/api/v1/design-primers", json={
        "sequence": "ATCG",
        "mode": "standard",
    })
    assert resp.status_code == 400
