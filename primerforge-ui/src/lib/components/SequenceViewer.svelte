<script lang="ts">
  import type { PrimerPairData, GeneInfo } from '$lib/types/pipeline';

  interface Props {
    gene: GeneInfo;
    pairs: PrimerPairData[];
    activePairIndex: number | null;
  }
  let { gene, pairs, activePairIndex = null }: Props = $props();

  const COLS = 60;

  interface Span { start: number; end: number; color: string; label: string; }

  let spans = $derived((): Span[] => {
    if (activePairIndex === null || !pairs[activePairIndex]) return [];
    const pair = pairs[activePairIndex];
    return [
      { start: pair.forward_start, end: pair.forward_start + pair.forward_length,
        color: 'rgba(0,212,255,0.3)', label: 'F' },
      { start: pair.reverse_start, end: pair.reverse_start + pair.reverse_length,
        color: 'rgba(0,255,136,0.3)', label: 'R' },
    ];
  });

  // Only show first 600 nt for performance
  let preview = $derived(gene ? gene.sequence_length : 0);
  let maxDisplay = 600;
  let displayLen = $derived(Math.min(preview, maxDisplay));

  function charColor(pos: number, spanList: Span[]): string {
    for (const s of spanList) {
      if (pos >= s.start && pos < s.end) return s.color;
    }
    return 'transparent';
  }

  function charFg(pos: number, spanList: Span[]): string {
    for (const s of spanList) {
      if (pos >= s.start && pos < s.end)
        return s.label === 'F' ? '#00d4ff' : '#00ff88';
    }
    return 'rgba(255,255,255,0.45)';
  }

  let rows = $derived(() => {
    if (!gene) return [];
    const seq = gene.sequence ?? '';
    const result: Array<{ rowStart: number; chars: string[] }> = [];
    for (let i = 0; i < displayLen; i += COLS) {
      result.push({ rowStart: i, chars: seq.slice(i, i + COLS).split('') });
    }
    return result;
  });
</script>

<div class="glass animate-slide-up" style="padding:1.25rem 1.5rem;">
  <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:0.75rem;">
    <span style="font-size:0.7rem;text-transform:uppercase;letter-spacing:0.1em;color:var(--muted);font-weight:600;">
      Sequence Preview
    </span>
    <div style="display:flex;gap:1rem;font-size:0.72rem;">
      <span style="display:flex;align-items:center;gap:0.3rem;color:var(--teal);">
        <span style="width:10px;height:10px;border-radius:2px;background:rgba(0,212,255,0.4);display:inline-block;"></span>
        Forward primer
      </span>
      <span style="display:flex;align-items:center;gap:0.3rem;color:var(--green);">
        <span style="width:10px;height:10px;border-radius:2px;background:rgba(0,255,136,0.4);display:inline-block;"></span>
        Reverse primer
      </span>
    </div>
  </div>

  <div style="overflow-x:auto;">
    <pre style="margin:0;font-family:var(--font-mono);font-size:0.68rem;line-height:1.9;
      white-space:pre;letter-spacing:0.05em;">{#each rows() as row}<span style="color:rgba(255,255,255,0.2);user-select:none;">{String(row.rowStart + 1).padStart(6, ' ')}  </span>{#each row.chars as ch, ci}{@const pos = row.rowStart + ci}<span style="background:{charColor(pos, spans())};color:{charFg(pos, spans())};transition:background 0.25s,color 0.25s;">{ch}</span>{/each}
{/each}</pre>
  </div>

  {#if displayLen < (gene?.sequence_length ?? 0)}
    <div style="margin-top:0.5rem;font-size:0.72rem;color:var(--muted);text-align:center;">
      Showing first {maxDisplay} of {gene?.sequence_length.toLocaleString()} nt
    </div>
  {/if}
</div>
