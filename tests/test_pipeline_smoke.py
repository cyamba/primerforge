"""End-to-end pipeline smoke tests with NCBI (and BLAST) mocked out.

The absence of any full-pipeline test is why the BLAST and SNP bugs shipped
unnoticed. These exercise gene → design → thermo → validate → PipelineResult
using a fake gene record, so they run offline and fast.
"""

import pytest

from primerforge.core import pipeline
from primerforge.models.gene import GeneResult, TranscriptInfo
from primerforge.models.primer import DesignMode
from primerforge.utils import ncbi_client

# ~450 bp of designable template (same shape as the primer_designer test fixture).
TEMPLATE = (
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


def _fake_gene_result() -> GeneResult:
    return GeneResult(
        gene_id=7157, symbol="TP53", name="tumor protein p53",
        organism="Homo sapiens", taxonomy_id=9606,
        transcript=TranscriptInfo(accession="NM_000546.6", length=len(TEMPLATE), exons=[]),
        sequence=TEMPLATE, exon_junction_positions=[],
    )


@pytest.fixture
def _fake_resolve(monkeypatch):
    async def fake(gene, organism, transcript_variant=None):
        return _fake_gene_result()
    monkeypatch.setattr(pipeline, "resolve_gene", fake)


@pytest.mark.asyncio
async def test_pipeline_standard_smoke(_fake_resolve):
    result = await pipeline.design_and_validate(
        gene="TP53", mode=DesignMode.STANDARD,
        product_size_range=(100, 300), num_return=3, skip_specificity=True,
    )
    assert result.gene_symbol == "TP53"
    assert len(result.validated_pairs) > 0
    assert result.validated_pairs[0].rank == 1
    # skip_specificity → specificity excluded, so a clean pair can reach a high score.
    assert 0 < result.validated_pairs[0].overall_score <= 100


@pytest.mark.asyncio
async def test_snp_mode_warns_and_makes_no_dbsnp_calls(_fake_resolve, monkeypatch):
    async def boom(*args, **kwargs):
        raise AssertionError("dbSNP should not be called while masking is unimplemented")

    monkeypatch.setattr(ncbi_client, "esearch", boom)
    monkeypatch.setattr(ncbi_client, "efetch", boom)

    result = await pipeline.design_and_validate(
        gene="TP53", mode=DesignMode.SNP_AWARE,
        product_size_range=(100, 300), num_return=2, skip_specificity=True,
    )
    assert result.snps_masked == 0
    assert any("SNP masking not yet implemented" in w for w in result.warnings)
