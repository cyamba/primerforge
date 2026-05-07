"""Tests for Pydantic models."""

from primerforge.models.gene import ExonInfo, GeneResult, SNPInfo, SNPMaskResult, TranscriptInfo
from primerforge.models.primer import DesignMode, DesignRequest, Oligo, OligoType, PrimerPair
from primerforge.models.blast import QualityVerdict, ValidationResult, ThermoResult


def test_design_request_qpcr_auto_config():
    req = DesignRequest(sequence="A" * 500, mode=DesignMode.QPCR)
    assert req.pick_probe is True
    assert req.product_size_range == (70, 200)


def test_design_request_rt_pcr_auto_config():
    req = DesignRequest(sequence="A" * 500, mode=DesignMode.RT_PCR)
    assert req.product_size_range == (80, 250)


def test_exon_info():
    exon = ExonInfo(number=1, start=0, end=100, length=100)
    assert exon.length == 100


def test_gene_result():
    tr = TranscriptInfo(accession="NM_007294.4", length=7000, exons=[])
    gr = GeneResult(
        gene_id=672, symbol="BRCA1", name="BRCA1 DNA repair associated",
        organism="Homo sapiens", taxonomy_id=9606, transcript=tr,
        sequence="ATGC" * 100,
    )
    assert gr.symbol == "BRCA1"
    assert len(gr.sequence) == 400


def test_snp_mask_result():
    result = SNPMaskResult(
        snps=[SNPInfo(rsid="rs1234", position=50, ref_allele="A", alt_alleles=["G"], maf=0.05)],
        masked_positions=[50],
        masked_sequence="A" * 50 + "N" + "A" * 49,
        original_sequence="A" * 100,
    )
    assert result.masked_sequence[50] == "N"
    assert len(result.masked_positions) == 1


def test_primer_pair_serialization():
    pair = PrimerPair(
        forward=Oligo(sequence="ATGCGATCG", oligo_type=OligoType.FORWARD, start=0, length=9, tm=55.0, gc_percent=55.6),
        reverse=Oligo(sequence="CGATCGCAT", oligo_type=OligoType.REVERSE, start=200, length=9, tm=55.0, gc_percent=55.6),
        product_size=200,
    )
    d = pair.model_dump()
    assert d["product_size"] == 200
    assert d["forward"]["sequence"] == "ATGCGATCG"
