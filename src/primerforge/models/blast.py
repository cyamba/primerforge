"""BLAST specificity and validation scoring models."""

from pydantic import BaseModel, Field


class BlastHit(BaseModel):
    """A single BLAST hit for a primer."""

    subject_id: str = Field(..., description="Subject sequence accession")
    subject_title: str = Field("", description="Subject sequence description")
    percent_identity: float = Field(..., description="Percent identity (%)")
    alignment_length: int = Field(..., description="Alignment length (bp)")
    mismatches: int = Field(..., description="Number of mismatches")
    gap_opens: int = Field(..., description="Number of gap openings")
    query_start: int = Field(..., description="Query start position")
    query_end: int = Field(..., description="Query end position")
    subject_start: int = Field(..., description="Subject start position")
    subject_end: int = Field(..., description="Subject end position")
    evalue: float = Field(..., description="E-value")
    bit_score: float = Field(..., description="Bit score")
    query_strand: str = Field("plus", description="Query strand (plus/minus)")
    subject_strand: str = Field("plus", description="Subject strand (plus/minus)")


class PotentialAmplicon(BaseModel):
    """A predicted off-target amplicon from BLAST analysis."""

    forward_hit: BlastHit = Field(..., description="Forward primer BLAST hit")
    reverse_hit: BlastHit = Field(..., description="Reverse primer BLAST hit")
    subject_id: str = Field(..., description="Target sequence accession")
    predicted_size: int = Field(..., description="Predicted amplicon size (bp)")
    is_intended_target: bool = Field(
        False, description="Whether this is the intended target"
    )


class SpecificityResult(BaseModel):
    """Result of specificity checking for a primer pair."""

    forward_hits: list[BlastHit] = Field(
        default_factory=list, description="BLAST hits for forward primer"
    )
    reverse_hits: list[BlastHit] = Field(
        default_factory=list, description="BLAST hits for reverse primer"
    )
    potential_amplicons: list[PotentialAmplicon] = Field(
        default_factory=list, description="Predicted off-target amplicons"
    )
    off_target_count: int = Field(0, description="Number of off-target amplicons")
    is_specific: bool = Field(True, description="Whether the pair is specific")
    specificity_score: float = Field(
        100.0, description="Specificity score (0-100, 100 = perfectly specific)"
    )
    checked: bool = Field(
        True,
        description="Whether BLAST actually ran. False = no DB / BLAST failed; "
        "is_specific and specificity_score are not meaningful and are excluded "
        "from the overall score.",
    )


class ThermoResult(BaseModel):
    """Thermodynamic analysis result for a primer pair."""

    forward_tm: float = Field(..., description="Forward primer Tm (°C)")
    reverse_tm: float = Field(..., description="Reverse primer Tm (°C)")
    tm_difference: float = Field(..., description="Tm difference between primers (°C)")
    probe_tm: float | None = Field(None, description="Probe Tm (°C)")
    forward_gc: float = Field(..., description="Forward primer GC%")
    reverse_gc: float = Field(..., description="Reverse primer GC%")
    forward_hairpin_tm: float = Field(0.0, description="Forward hairpin Tm (°C)")
    reverse_hairpin_tm: float = Field(0.0, description="Reverse hairpin Tm (°C)")
    pair_dimer_tm: float = Field(0.0, description="Cross-dimer Tm (°C)")
    forward_self_dimer_tm: float = Field(0.0, description="Forward self-dimer Tm (°C)")
    reverse_self_dimer_tm: float = Field(0.0, description="Reverse self-dimer Tm (°C)")
    forward_end_stability: float = Field(0.0, description="Forward 3' ΔG (kcal/mol)")
    reverse_end_stability: float = Field(0.0, description="Reverse 3' ΔG (kcal/mol)")
    thermo_score: float = Field(
        100.0, description="Thermodynamic quality score (0-100)"
    )


class QualityVerdict(BaseModel):
    """Pass/fail verdict on a single quality criterion."""

    criterion: str = Field(..., description="Criterion name")
    passed: bool = Field(..., description="Whether the criterion passed")
    value: float | str = Field(..., description="Measured value")
    threshold: str = Field(..., description="Acceptable range or threshold")
    weight: float = Field(1.0, description="Weight in overall score")


class ValidationResult(BaseModel):
    """Full validation result for a primer pair."""

    pair_index: int = Field(..., description="Index in the design result")
    overall_score: float = Field(..., description="Overall quality score (0-100)")
    rank: int = Field(..., description="Rank among all pairs (1 = best)")
    verdicts: list[QualityVerdict] = Field(..., description="Per-criterion verdicts")
    specificity: SpecificityResult | None = Field(
        None, description="Specificity check result"
    )
    thermodynamics: ThermoResult = Field(..., description="Thermodynamic analysis")
    passed: bool = Field(..., description="Whether the pair passes all critical criteria")
    warnings: list[str] = Field(default_factory=list, description="Validation warnings")


class PipelineResult(BaseModel):
    """Full pipeline output: gene → validated, ranked primer pairs."""

    gene_symbol: str = Field(..., description="Input gene symbol")
    gene_id: int = Field(..., description="NCBI Gene ID")
    organism: str = Field(..., description="Organism")
    transcript_accession: str = Field(..., description="Transcript used")
    mode: str = Field(..., description="Design mode used")
    validated_pairs: list[ValidationResult] = Field(
        ..., description="Validated and ranked primer pairs"
    )
    primer_pairs: list[dict] = Field(
        ..., description="Raw primer pair data (for export)"
    )
    snps_masked: int = Field(0, description="Number of SNP positions masked")
    warnings: list[str] = Field(default_factory=list, description="Pipeline warnings")
