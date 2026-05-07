"""Thermodynamic analysis of primer pairs and oligos."""

import structlog

from primerforge.models.blast import ThermoResult
from primerforge.models.primer import PrimerPair

logger = structlog.get_logger()

try:
    import primer3
except ImportError:
    primer3 = None


def analyze_thermodynamics(
    pair: PrimerPair,
    mv_conc: float = 50.0,
    dv_conc: float = 1.5,
    dntp_conc: float = 0.6,
    dna_conc: float = 250.0,
) -> ThermoResult:
    """Perform detailed thermodynamic analysis on a primer pair.

    Checks self-dimers, cross-dimers, hairpins, and Tm accuracy
    using Primer3's thermodynamic engine.

    Args:
        pair: Primer pair to analyze
        mv_conc: Monovalent cation concentration (mM)
        dv_conc: Divalent cation concentration (mM)
        dntp_conc: dNTP concentration (mM)
        dna_conc: DNA concentration (nM)

    Returns:
        ThermoResult with comprehensive thermodynamic analysis
    """
    fwd_seq = pair.forward.sequence
    rev_seq = pair.reverse.sequence

    if primer3 is not None:
        thermo_args = {
            "mv_conc": mv_conc,
            "dv_conc": dv_conc,
            "dntp_conc": dntp_conc,
            "dna_conc": dna_conc,
        }

        # Calculate Tm using SantaLucia method
        fwd_tm = primer3.calc_tm(fwd_seq, **thermo_args)
        rev_tm = primer3.calc_tm(rev_seq, **thermo_args)

        # Self-dimer analysis
        fwd_self_dimer = primer3.calc_homodimer(fwd_seq, **thermo_args)
        rev_self_dimer = primer3.calc_homodimer(rev_seq, **thermo_args)

        # Cross-dimer analysis
        pair_dimer = primer3.calc_heterodimer(fwd_seq, rev_seq, **thermo_args)

        # Hairpin analysis
        fwd_hairpin = primer3.calc_hairpin(fwd_seq, **thermo_args)
        rev_hairpin = primer3.calc_hairpin(rev_seq, **thermo_args)

        # End stability (3' end ΔG) — requires template seq as second arg
        # Use the reverse complement of the other primer as a proxy
        try:
            fwd_end = primer3.calc_end_stability(fwd_seq, rev_seq, **thermo_args)
            rev_end = primer3.calc_end_stability(rev_seq, fwd_seq, **thermo_args)
        except Exception:
            fwd_end = None
            rev_end = None

        fwd_self_dimer_tm = fwd_self_dimer.tm if hasattr(fwd_self_dimer, "tm") else 0.0
        rev_self_dimer_tm = rev_self_dimer.tm if hasattr(rev_self_dimer, "tm") else 0.0
        pair_dimer_tm = pair_dimer.tm if hasattr(pair_dimer, "tm") else 0.0
        fwd_hairpin_tm = fwd_hairpin.tm if hasattr(fwd_hairpin, "tm") else 0.0
        rev_hairpin_tm = rev_hairpin.tm if hasattr(rev_hairpin, "tm") else 0.0
        fwd_end_dg = fwd_end.dg / 1000.0 if hasattr(fwd_end, "dg") else 0.0
        rev_end_dg = rev_end.dg / 1000.0 if hasattr(rev_end, "dg") else 0.0

        # Probe Tm (if present)
        probe_tm = None
        if pair.probe:
            probe_tm = primer3.calc_tm(pair.probe.sequence, **thermo_args)
    else:
        # Fallback: use values from Primer3 design output
        fwd_tm = pair.forward.tm
        rev_tm = pair.reverse.tm
        fwd_self_dimer_tm = pair.forward.self_any_th
        rev_self_dimer_tm = pair.reverse.self_any_th
        pair_dimer_tm = pair.pair_any_th
        fwd_hairpin_tm = pair.forward.hairpin_th
        rev_hairpin_tm = pair.reverse.hairpin_th
        fwd_end_dg = pair.forward.end_stability
        rev_end_dg = pair.reverse.end_stability
        probe_tm = pair.probe.tm if pair.probe else None

    tm_diff = abs(fwd_tm - rev_tm)

    # Calculate thermodynamic quality score
    score = _calculate_thermo_score(
        fwd_tm=fwd_tm,
        rev_tm=rev_tm,
        tm_diff=tm_diff,
        fwd_hairpin_tm=fwd_hairpin_tm,
        rev_hairpin_tm=rev_hairpin_tm,
        fwd_self_dimer_tm=fwd_self_dimer_tm,
        rev_self_dimer_tm=rev_self_dimer_tm,
        pair_dimer_tm=pair_dimer_tm,
        fwd_gc=pair.forward.gc_percent,
        rev_gc=pair.reverse.gc_percent,
    )

    return ThermoResult(
        forward_tm=round(fwd_tm, 1),
        reverse_tm=round(rev_tm, 1),
        tm_difference=round(tm_diff, 1),
        probe_tm=round(probe_tm, 1) if probe_tm else None,
        forward_gc=round(pair.forward.gc_percent, 1),
        reverse_gc=round(pair.reverse.gc_percent, 1),
        forward_hairpin_tm=round(fwd_hairpin_tm, 1),
        reverse_hairpin_tm=round(rev_hairpin_tm, 1),
        pair_dimer_tm=round(pair_dimer_tm, 1),
        forward_self_dimer_tm=round(fwd_self_dimer_tm, 1),
        reverse_self_dimer_tm=round(rev_self_dimer_tm, 1),
        forward_end_stability=round(fwd_end_dg, 2),
        reverse_end_stability=round(rev_end_dg, 2),
        thermo_score=round(score, 1),
    )


def _calculate_thermo_score(
    fwd_tm: float,
    rev_tm: float,
    tm_diff: float,
    fwd_hairpin_tm: float,
    rev_hairpin_tm: float,
    fwd_self_dimer_tm: float,
    rev_self_dimer_tm: float,
    pair_dimer_tm: float,
    fwd_gc: float,
    rev_gc: float,
) -> float:
    """Calculate a 0-100 thermodynamic quality score.

    Scoring criteria:
    - Tm in optimal range (57-63°C): up to 25 points
    - Low Tm difference (<2°C ideal): up to 20 points
    - GC content in range (40-60%): up to 15 points
    - Low hairpin Tm: up to 15 points
    - Low self-dimer Tm: up to 15 points
    - Low cross-dimer Tm: up to 10 points
    """
    score = 0.0

    # Tm range (25 points)
    avg_tm = (fwd_tm + rev_tm) / 2
    if 57.0 <= avg_tm <= 63.0:
        score += 25.0
    elif 55.0 <= avg_tm <= 65.0:
        score += 20.0
    elif 50.0 <= avg_tm <= 70.0:
        score += 10.0

    # Tm difference (20 points)
    if tm_diff <= 1.0:
        score += 20.0
    elif tm_diff <= 2.0:
        score += 15.0
    elif tm_diff <= 3.0:
        score += 10.0
    elif tm_diff <= 5.0:
        score += 5.0

    # GC content (15 points)
    avg_gc = (fwd_gc + rev_gc) / 2
    if 45.0 <= avg_gc <= 55.0:
        score += 15.0
    elif 40.0 <= avg_gc <= 60.0:
        score += 12.0
    elif 35.0 <= avg_gc <= 65.0:
        score += 8.0
    elif 30.0 <= avg_gc <= 70.0:
        score += 4.0

    # Hairpin (15 points)
    max_hairpin = max(fwd_hairpin_tm, rev_hairpin_tm)
    if max_hairpin < 30.0:
        score += 15.0
    elif max_hairpin < 40.0:
        score += 10.0
    elif max_hairpin < 50.0:
        score += 5.0

    # Self-dimers (15 points)
    max_self_dimer = max(fwd_self_dimer_tm, rev_self_dimer_tm)
    if max_self_dimer < 30.0:
        score += 15.0
    elif max_self_dimer < 40.0:
        score += 10.0
    elif max_self_dimer < 50.0:
        score += 5.0

    # Cross-dimers (10 points)
    if pair_dimer_tm < 30.0:
        score += 10.0
    elif pair_dimer_tm < 40.0:
        score += 7.0
    elif pair_dimer_tm < 50.0:
        score += 3.0

    return min(100.0, score)
