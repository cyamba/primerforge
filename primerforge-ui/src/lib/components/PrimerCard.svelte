<script lang="ts">
  import ScoreRadar from './ScoreRadar.svelte';
  import ThermoPanel from './ThermoPanel.svelte';
  import type { ValidationResult, PrimerPairData, ThermoData, SpecificityData } from '$lib/types/pipeline';

  interface Props {
    validation: ValidationResult;
    pair: PrimerPairData;
    thermo: ThermoData | undefined;
    specificity: SpecificityData | undefined;
    staggerClass: string;
    onHover: (idx: number | null) => void;
  }
  let { validation, pair, thermo, specificity, staggerClass, onHover }: Props = $props();

  let expanded = $state(false);

  function scoreClass(s: number) {
    return s >= 80 ? 'score-high' : s >= 50 ? 'score-mid' : 'score-low';
  }
  function scoreBg(s: number) {
    return s >= 80 ? 'rgba(0,255,136,0.1)' : s >= 50 ? 'rgba(245,158,11,0.1)' : 'rgba(239,68,68,0.1)';
  }
  function scoreBorder(s: number) {
    return s >= 80 ? 'rgba(0,255,136,0.25)' : s >= 50 ? 'rgba(245,158,11,0.25)' : 'rgba(239,68,68,0.25)';
  }

  function copySeq(seq: string) {
    navigator.clipboard?.writeText(seq);
  }

  const specificityLabel = $derived(() => {
    if (!specificity) return { text: 'Skipped', color: 'var(--muted)' };
    if (specificity.is_specific === null) return { text: 'Error', color: 'var(--amber)' };
    return specificity.off_target_count === 0
      ? { text: '0 off-targets', color: 'var(--green)' }
      : { text: `${specificity.off_target_count} off-target${specificity.off_target_count === 1 ? '' : 's'}`, color: 'var(--amber)' };
  });
</script>

<div
  class="glass animate-slide-up {staggerClass}"
  style="padding:1.25rem 1.5rem;cursor:default;transition:background 0.2s;"
  onmouseenter={() => onHover(validation.pair_index)}
  onmouseleave={() => onHover(null)}
>
  <!-- Header row -->
  <div style="display:flex;align-items:flex-start;gap:1rem;justify-content:space-between;flex-wrap:wrap;">
    <div style="display:flex;align-items:center;gap:0.75rem;">
      <!-- Rank badge -->
      <div style="
        width:36px;height:36px;border-radius:8px;
        background:{scoreBg(validation.overall_score)};
        border:1px solid {scoreBorder(validation.overall_score)};
        display:flex;align-items:center;justify-content:center;
        font-size:1.1rem;font-weight:800;font-family:var(--font-mono);
        flex-shrink:0;
      " class={scoreClass(validation.overall_score)}>#{validation.rank}</div>

      <!-- Sequences preview -->
      <div>
        <div style="display:flex;align-items:center;gap:0.5rem;margin-bottom:0.2rem;">
          <span style="font-size:0.65rem;color:var(--teal);text-transform:uppercase;
            letter-spacing:0.08em;font-weight:600;">FWD</span>
          <span style="font-family:var(--font-mono);font-size:0.78rem;color:#e2e8f0;
            letter-spacing:0.04em;">{pair.forward_sequence}</span>
          <button onclick={() => copySeq(pair.forward_sequence)} style="background:none;border:none;
            cursor:pointer;color:var(--muted);padding:0;opacity:0.6;transition:opacity 0.15s;"
            title="Copy">
            <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
              <rect x="9" y="9" width="13" height="13" rx="2"/><path d="M5 15H4a2 2 0 01-2-2V4a2 2 0 012-2h9a2 2 0 012 2v1"/>
            </svg>
          </button>
        </div>
        <div style="display:flex;align-items:center;gap:0.5rem;">
          <span style="font-size:0.65rem;color:var(--green);text-transform:uppercase;
            letter-spacing:0.08em;font-weight:600;">REV</span>
          <span style="font-family:var(--font-mono);font-size:0.78rem;color:#e2e8f0;
            letter-spacing:0.04em;">{pair.reverse_sequence}</span>
          <button onclick={() => copySeq(pair.reverse_sequence)} style="background:none;border:none;
            cursor:pointer;color:var(--muted);padding:0;opacity:0.6;transition:opacity 0.15s;"
            title="Copy">
            <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
              <rect x="9" y="9" width="13" height="13" rx="2"/><path d="M5 15H4a2 2 0 01-2-2V4a2 2 0 012-2h9a2 2 0 012 2v1"/>
            </svg>
          </button>
        </div>
      </div>
    </div>

    <!-- Right stats -->
    <div style="display:flex;gap:1rem;align-items:center;flex-wrap:wrap;">
      <div style="text-align:right;">
        <div style="font-size:0.7rem;color:var(--muted);text-transform:uppercase;letter-spacing:0.06em;">Product</div>
        <div style="font-size:0.9rem;font-weight:700;font-family:var(--font-mono);color:var(--teal);">
          {pair.product_size} bp
        </div>
      </div>
      <div style="text-align:right;">
        <div style="font-size:0.7rem;color:var(--muted);text-transform:uppercase;letter-spacing:0.06em;">Specificity</div>
        <div style="font-size:0.85rem;font-weight:600;font-family:var(--font-mono);color:{specificityLabel().color};">
          {specificityLabel().text}
        </div>
      </div>
      <div style="text-align:right;">
        <div style="font-size:0.7rem;color:var(--muted);text-transform:uppercase;letter-spacing:0.06em;">Score</div>
        <div style="font-size:1.3rem;font-weight:800;font-family:var(--font-mono);"
          class={scoreClass(validation.overall_score)}>
          {Math.round(validation.overall_score)}
        </div>
      </div>

      <!-- Expand toggle -->
      <button onclick={() => expanded = !expanded}
        style="background:rgba(255,255,255,0.06);border:1px solid var(--border);
        border-radius:6px;width:30px;height:30px;cursor:pointer;color:#e2e8f0;
        display:flex;align-items:center;justify-content:center;transition:background 0.15s;flex-shrink:0;">
        <svg width="14" height="14" viewBox="0 0 14 14" fill="none" stroke="currentColor" stroke-width="2"
          style="transition:transform 0.2s;transform:rotate({expanded ? 180 : 0}deg);">
          <path d="M2 5l5 5 5-5"/>
        </svg>
      </button>
    </div>
  </div>

  <!-- Expanded detail -->
  {#if expanded}
    <div class="animate-slide-up" style="margin-top:1.25rem;padding-top:1.25rem;
      border-top:1px solid var(--border);">
      <div style="display:flex;gap:1.5rem;flex-wrap:wrap;align-items:flex-start;">
        <!-- Radar -->
        {#if validation.verdicts.length > 0}
          <div style="flex-shrink:0;">
            <ScoreRadar verdicts={validation.verdicts} score={validation.overall_score} />
          </div>
        {/if}

        <!-- Thermo + verdicts -->
        <div style="flex:1;min-width:260px;display:flex;flex-direction:column;gap:1rem;">
          {#if thermo}
            <div>
              <div style="font-size:0.68rem;color:var(--muted);text-transform:uppercase;
                letter-spacing:0.08em;margin-bottom:0.5rem;font-weight:600;">Thermodynamics</div>
              <ThermoPanel {thermo} />
            </div>
          {/if}

          <!-- Verdict table -->
          <div>
            <div style="font-size:0.68rem;color:var(--muted);text-transform:uppercase;
              letter-spacing:0.08em;margin-bottom:0.5rem;font-weight:600;">Quality criteria</div>
            <div style="display:flex;flex-direction:column;gap:0.3rem;">
              {#each validation.verdicts as v}
                <div style="display:flex;align-items:center;justify-content:space-between;
                  padding:0.3rem 0.6rem;border-radius:5px;
                  background:{v.passed ? 'rgba(0,255,136,0.05)' : 'rgba(239,68,68,0.05)'};
                  border:1px solid {v.passed ? 'rgba(0,255,136,0.1)' : 'rgba(239,68,68,0.1)'};">
                  <span style="font-size:0.75rem;color:rgba(255,255,255,0.6);">{v.criterion}</span>
                  <div style="display:flex;align-items:center;gap:0.6rem;">
                    <span style="font-size:0.75rem;font-family:var(--font-mono);
                      color:{v.passed ? 'var(--green)' : 'var(--danger)'};">{v.value}</span>
                    <span style="font-size:0.65rem;color:var(--muted);">/{v.threshold}</span>
                    <span style="font-size:0.8rem;">{v.passed ? '✓' : '✗'}</span>
                  </div>
                </div>
              {/each}
            </div>
          </div>

          <!-- Exon junction badge -->
          {#if pair.spans_exon_junction}
            <div style="display:inline-flex;align-items:center;gap:0.4rem;
              background:rgba(192,132,252,0.1);border:1px solid rgba(192,132,252,0.25);
              border-radius:20px;padding:0.25rem 0.75rem;font-size:0.72rem;color:var(--purple);">
              ⬡ Spans exon-exon junction
            </div>
          {/if}

          <!-- Probe -->
          {#if pair.probe_sequence}
            <div>
              <div style="font-size:0.68rem;color:var(--muted);text-transform:uppercase;
                letter-spacing:0.08em;margin-bottom:0.25rem;font-weight:600;">Probe (TaqMan)</div>
              <div style="display:flex;align-items:center;gap:0.5rem;">
                <span style="font-family:var(--font-mono);font-size:0.78rem;
                  color:var(--amber);">{pair.probe_sequence}</span>
                <span style="font-size:0.75rem;color:var(--muted);font-family:var(--font-mono);">
                  Tm {pair.probe_tm?.toFixed(1)}°C
                </span>
              </div>
            </div>
          {/if}

          <!-- Warnings -->
          {#each validation.warnings as w}
            <div style="font-size:0.72rem;color:var(--amber);display:flex;align-items:center;gap:0.3rem;">
              ⚠ {w}
            </div>
          {/each}
        </div>
      </div>
    </div>
  {/if}
</div>
