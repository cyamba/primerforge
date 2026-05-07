<script lang="ts">
  import type { ThermoData } from '$lib/types/pipeline';

  interface Props { thermo: ThermoData; }
  let { thermo }: Props = $props();

  function tmColor(tm: number) {
    return tm >= 57 && tm <= 63 ? 'var(--green)' : 'var(--amber)';
  }
  function dimerColor(tm: number) {
    return tm < 40 ? 'var(--green)' : tm < 47 ? 'var(--amber)' : 'var(--danger)';
  }

  const metrics = $derived([
    { label: 'Fwd Tm',    value: `${thermo.forward_tm.toFixed(1)}°C`, color: tmColor(thermo.forward_tm) },
    { label: 'Rev Tm',    value: `${thermo.reverse_tm.toFixed(1)}°C`, color: tmColor(thermo.reverse_tm) },
    { label: 'ΔTm',       value: `${thermo.tm_difference.toFixed(1)}°C`,
      color: thermo.tm_difference <= 1 ? 'var(--green)' : thermo.tm_difference <= 3 ? 'var(--amber)' : 'var(--danger)' },
    { label: 'Fwd GC',    value: `${thermo.forward_gc.toFixed(0)}%`,
      color: thermo.forward_gc >= 40 && thermo.forward_gc <= 60 ? 'var(--green)' : 'var(--amber)' },
    { label: 'Rev GC',    value: `${thermo.reverse_gc.toFixed(0)}%`,
      color: thermo.reverse_gc >= 40 && thermo.reverse_gc <= 60 ? 'var(--green)' : 'var(--amber)' },
    { label: 'Cross-dimer', value: `${thermo.pair_dimer_tm.toFixed(1)}°C`, color: dimerColor(thermo.pair_dimer_tm) },
    { label: 'Fwd Hairpin', value: `${thermo.forward_hairpin_tm.toFixed(1)}°C`, color: dimerColor(thermo.forward_hairpin_tm) },
    { label: 'Rev Hairpin', value: `${thermo.reverse_hairpin_tm.toFixed(1)}°C`, color: dimerColor(thermo.reverse_hairpin_tm) },
  ]);
</script>

<div style="display:grid;grid-template-columns:repeat(4,1fr);gap:0.5rem;">
  {#each metrics as m}
    <div style="background:rgba(255,255,255,0.03);border:1px solid var(--border);
      border-radius:7px;padding:0.5rem 0.6rem;text-align:center;">
      <div style="font-size:1rem;font-weight:700;font-family:var(--font-mono);color:{m.color};">
        {m.value}
      </div>
      <div style="font-size:0.65rem;color:var(--muted);margin-top:1px;text-transform:uppercase;
        letter-spacing:0.04em;">{m.label}</div>
    </div>
  {/each}
</div>
