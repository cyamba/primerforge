"""Gene and sequence data models."""

from pydantic import BaseModel, Field


class ExonInfo(BaseModel):
    """A single exon within a transcript."""

    number: int = Field(..., description="Exon number (1-based)")
    start: int = Field(..., description="Start position in mRNA (0-based)")
    end: int = Field(..., description="End position in mRNA (exclusive)")
    length: int = Field(..., description="Exon length in bp")


class TranscriptInfo(BaseModel):
    """A transcript (mRNA) record for a gene."""

    accession: str = Field(..., description="RefSeq accession (e.g. NM_007294.4)")
    length: int = Field(..., description="Total transcript length in bp")
    cds_start: int | None = Field(None, description="CDS start position (0-based)")
    cds_end: int | None = Field(None, description="CDS end position (exclusive)")
    exons: list[ExonInfo] = Field(default_factory=list, description="Exon boundaries")


class GeneResult(BaseModel):
    """Result of resolving a gene to its sequence and metadata."""

    gene_id: int = Field(..., description="NCBI Gene ID")
    symbol: str = Field(..., description="Official gene symbol")
    name: str = Field(..., description="Full gene name")
    organism: str = Field(..., description="Organism name")
    taxonomy_id: int = Field(..., description="NCBI Taxonomy ID")
    transcript: TranscriptInfo = Field(..., description="Selected transcript")
    sequence: str = Field(..., description="mRNA sequence (5' to 3')")
    exon_junction_positions: list[int] = Field(
        default_factory=list,
        description="Positions of exon-exon junctions in the mRNA",
    )


class SNPInfo(BaseModel):
    """A single nucleotide polymorphism in the target region."""

    rsid: str = Field(..., description="dbSNP rs ID (e.g. rs1234)")
    position: int = Field(..., description="Position in mRNA sequence (0-based)")
    ref_allele: str = Field(..., description="Reference allele")
    alt_alleles: list[str] = Field(..., description="Alternative alleles")
    maf: float = Field(..., description="Minor allele frequency")


class SNPMaskResult(BaseModel):
    """Result of SNP fetching and masking."""

    snps: list[SNPInfo] = Field(default_factory=list, description="SNPs found")
    masked_positions: list[int] = Field(
        default_factory=list,
        description="Positions masked with N in the sequence",
    )
    masked_sequence: str = Field(..., description="Sequence with SNP positions replaced by N")
    original_sequence: str = Field(..., description="Original unmasked sequence")
    warning: str | None = Field(
        None, description="Set when masking could not be performed (e.g. not yet implemented)"
    )
