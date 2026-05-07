"""Tests for the primer designer module using real Primer3."""

import pytest
from primerforge.core.primer_designer import design_primers
from primerforge.models.primer import DesignMode, DesignRequest

# Portion of human GAPDH mRNA - well characterized test sequence
GAPDH_SEQ = (
    "GCTTGCATGCCTGCAGGTCGACTCTAGAGGATCCCCCTACATTTTAGCATCAGTGAGTAC"
    "AGCATGCTTACTGGAAGAGAGGGTCATGCAACAGATTAGGAGGTAAGTTTGCAAAGGCAG"
    "GCTAAGGAGGAGACGCACTGAATGCCATGGTAAGAACTCTGGACATAAAAATATTGGAAG"
    "TTGTTGAGCAAGTGAAAAAAATGTTTGGAAGTGTTACTTTAGCAATGGCAAGAATGATAG"
    "TATGGAATAGATTGGCAGAATGAAGGCAAAATGATTAGACATATTGCATTAAGGTAAAAAA"
    "TGATAACTGAAGAATTATGTGCCACACTTATTAATAAGAAAGAATATGTGAACCTTGCAGA"
    "TGTTTCCCTCTAGTAG"
)


def test_standard_design():
    req = DesignRequest(sequence=GAPDH_SEQ, mode=DesignMode.STANDARD, product_size_range=(80, 250), num_return=3)
    result = design_primers(req)
    assert len(result.pairs) > 0
    assert result.mode == DesignMode.STANDARD


def test_primer_properties():
    req = DesignRequest(sequence=GAPDH_SEQ, mode=DesignMode.STANDARD, product_size_range=(80, 250), num_return=3)
    result = design_primers(req)
    for pair in result.pairs:
        assert 18 <= len(pair.forward.sequence) <= 25
        assert 18 <= len(pair.reverse.sequence) <= 25
        assert 50 <= pair.forward.tm <= 70
        assert 80 <= pair.product_size <= 250
        assert pair.probe is None


def test_qpcr_returns_probe():
    req = DesignRequest(sequence=GAPDH_SEQ, mode=DesignMode.QPCR, product_size_range=(70, 200), num_return=3)
    result = design_primers(req)
    assert len(result.pairs) > 0
    probes = sum(1 for p in result.pairs if p.probe is not None)
    assert probes > 0


def test_snp_aware_avoids_masked():
    seq_list = list(GAPDH_SEQ)
    for i in range(100, 110):
        seq_list[i] = "N"
    masked = "".join(seq_list)
    req = DesignRequest(sequence=GAPDH_SEQ, mode=DesignMode.SNP_AWARE, masked_sequence=masked, product_size_range=(80, 250), num_return=5)
    result = design_primers(req)
    for pair in result.pairs:
        assert "N" not in pair.forward.sequence
        assert "N" not in pair.reverse.sequence


def test_short_sequence_fails():
    from primerforge.exceptions import DesignError
    req = DesignRequest(sequence="ATGCGATCG", mode=DesignMode.STANDARD, product_size_range=(100, 300), num_return=3)
    with pytest.raises(DesignError):
        design_primers(req)


def test_rt_pcr_with_junctions():
    # Use a junction in the middle of the sequence where primers can flank it
    req = DesignRequest(sequence=GAPDH_SEQ, mode=DesignMode.RT_PCR, exon_junctions=[180], product_size_range=(80, 300), num_return=5)
    result = design_primers(req)
    assert len(result.pairs) > 0
    assert result.mode == DesignMode.RT_PCR
