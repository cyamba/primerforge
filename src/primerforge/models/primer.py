"""Primer design and analysis data models."""

from enum import Enum

from pydantic import BaseModel, Field


class DesignMode(str, Enum):
    """Primer design modes."""

    STANDARD = "standard"
    QPCR = "qpcr"
    RT_PCR = "rt_pcr"
    SNP_AWARE = "snp_aware"


class OligoType(str, Enum):
    """Oligo classification."""

    FORWARD = "forward"
    REVERSE = "reverse"
    PROBE = "probe"


class Oligo(BaseModel):
    """A single oligonucleotide (primer or probe)."""

    sequence: str = Field(..., description="5' to 3' sequence")
    oligo_type: OligoType = Field(..., description="Forward, reverse, or probe")
    start: int = Field(..., description="Start position on template (0-based)")
    length: int = Field(..., description="Oligo length in bp")
    tm: float = Field(..., description="Melting temperature (°C)")
    gc_percent: float = Field(..., description="GC content (%)")
    self_any_th: float = Field(0.0, description="Self-complementarity score (any)")
    self_end_th: float = Field(0.0, description="Self-complementarity score (3' end)")
    hairpin_th: float = Field(0.0, description="Hairpin formation Tm (°C)")
    end_stability: float = Field(0.0, description="3' end stability (ΔG kcal/mol)")


class PrimerPair(BaseModel):
    """A forward + reverse primer pair, optionally with a probe."""

    forward: Oligo = Field(..., description="Forward primer")
    reverse: Oligo = Field(..., description="Reverse primer")
    probe: Oligo | None = Field(None, description="Internal probe (for qPCR/TaqMan)")
    product_size: int = Field(..., description="Expected amplicon size (bp)")
    pair_any_th: float = Field(0.0, description="Pair complementarity (any)")
    pair_end_th: float = Field(0.0, description="Pair complementarity (3' end)")
    spans_exon_junction: bool = Field(
        False, description="Whether the amplicon spans an exon-exon junction"
    )
    exon_junctions_spanned: list[int] = Field(
        default_factory=list,
        description="Exon junction positions within the amplicon",
    )


class DesignRequest(BaseModel):
    """Input parameters for primer design."""

    sequence: str = Field(..., description="Template sequence (5' to 3')")
    mode: DesignMode = Field(DesignMode.STANDARD, description="Design mode")
    product_size_range: tuple[int, int] = Field(
        (100, 300), description="Amplicon size range (min, max)"
    )
    tm_range: tuple[float, float, float] = Field(
        (57.0, 60.0, 63.0), description="Tm (min, opt, max)"
    )
    gc_range: tuple[float, float] = Field((40.0, 60.0), description="GC% (min, max)")
    primer_size_range: tuple[int, int, int] = Field(
        (18, 20, 25), description="Primer length (min, opt, max)"
    )
    num_return: int = Field(5, description="Number of primer pairs to return")
    included_region: tuple[int, int] | None = Field(
        None, description="Region to target (start, length)"
    )
    excluded_regions: list[tuple[int, int]] = Field(
        default_factory=list,
        description="Regions to exclude (start, length) pairs",
    )
    masked_sequence: str | None = Field(
        None, description="SNP-masked sequence (N at polymorphic sites)"
    )
    exon_junctions: list[int] = Field(
        default_factory=list,
        description="Exon junction positions for RT-PCR mode",
    )
    pick_probe: bool = Field(False, description="Also design internal probe (TaqMan)")

    def model_post_init(self, __context) -> None:
        """Auto-configure based on mode."""
        if self.mode == DesignMode.QPCR:
            self.pick_probe = True
            if self.product_size_range == (100, 300):
                self.product_size_range = (70, 200)
        elif self.mode == DesignMode.RT_PCR:
            if self.product_size_range == (100, 300):
                self.product_size_range = (80, 250)


class DesignResult(BaseModel):
    """Result of primer design (before validation)."""

    pairs: list[PrimerPair] = Field(..., description="Designed primer pairs")
    mode: DesignMode = Field(..., description="Design mode used")
    template_length: int = Field(..., description="Template sequence length")
    warnings: list[str] = Field(default_factory=list, description="Design warnings")
