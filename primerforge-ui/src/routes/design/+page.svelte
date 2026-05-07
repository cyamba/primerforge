<script lang="ts">
  import { onMount } from 'svelte';
  import { page } from '$app/stores';
  import { goto } from '$app/navigation';
  import PipelineTracker from '$lib/components/PipelineTracker.svelte';
  import GeneInfoCard from '$lib/components/GeneInfoCard.svelte';
  import SequenceViewer from '$lib/components/SequenceViewer.svelte';
  import PrimerCard from '$lib/components/PrimerCard.svelte';
  import { startPipeline } from '$lib/api/stream';
  import {
    pipelineStatus, stages, geneInfo, snpsMasked, primersDesigned,
    thermoResults, specificityResults, pipelineResult, errorMessage,
  } from '$lib/stores/pipeline';

  let activePairIndex = $state<number | null>(null);

  const STAGGER = ['stagger-1','stagger-2','stagger-3','stagger-4','stagger-5'];

  onMount(() => {
    const params = $page.url.searchParams;
    if (!params.get('gene')) {
      goto('/');
      return;
    }
    startPipeline(params);
  });

  function exportCsv() {
    const result = $pipelineResult;
    if (!result) return;
    const headers = ['rank','forward_sequence','forward_tm','forward_gc','reverse_sequence','reverse_tm','reverse_gc','product_size','score'];
    const rows = result.primer_pairs.map((p, idx) => {
      const v = result.validated_pairs.find(vp => vp.pair_index === idx);
      const rank = v?.rank ?? idx + 1;
      return [rank, p.forward_sequence, p.forward_tm, p.forward_gc, p.reverse_sequence, p.reverse_tm, p.reverse_gc, p.product_size, v?.overall_score.toFixed(1) ?? ''].join(',');
    });
    const csv = [headers.join(','), ...rows].join('\n');
    const blob = new Blob([csv], { type: 'text/csv' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `${result.gene_symbol}_primers.csv`;
    a.click();
    URL.revokeObjectURL(url);
  }

  let gene = $page.url.searchParams.get('gene') ?? '';
  let mode = $page.url.searchParams.get('mode') ?? 'standard';

  function navHover(e: MouseEvent, enter: boolean) {
    (e.currentTarget as HTMLElement).style.color = enter ? '#00d4ff' : 'rgba(255,255,255,0.35)';
  }
</script>

<div style="padding:1.5rem 1.5rem 3rem;max-width:1200px;margin:0 auto;">

  <!-- Top bar -->
  <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:1.5rem;flex-wrap:wrap;gap:1rem;">
    <div style="display:flex;align-items:center;gap:1rem;">
      <a href="/"
        style="display:flex;align-items:center;gap:0.4rem;color:var(--muted);font-size:0.82rem;text-decoration:none;transition:color 0.15s;"
        onmouseover={(e) => navHover(e, true)}
        onmouseout={(e) => navHover(e, false)}>
        <svg width="14" height="14" viewBox="0 0 14 14" fill="none" stroke="currentColor" stroke-width="2">
          <path d="M9 2L4 7l5 5"/>
        </svg>
        New design
      </a>
      <span style="color:rgba(255,255,255,0.15);">|</span>
      <span style="font-family:var(--font-mono);font-size:0.9rem;color:#e2e8f0;font-weight:600;">{gene}</span>
      <span style="font-size:0.72rem;background:rgba(0,212,255,0.08);border:1px solid rgba(0,212,255,0.15);
        border-radius:4px;padding:0.15rem 0.5rem;color:var(--teal);text-transform:uppercase;
        letter-spacing:0.06em;">{mode}</span>
    </div>

    {#if $pipelineStatus === 'complete'}
      <button class="pf-btn" onclick={exportCsv}
        style="background:rgba(0,255,136,0.1);border:1px solid rgba(0,255,136,0.2);color:var(--green);
          font-size:0.8rem;padding:0.45rem 1rem;">
        <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
          <path d="M12 16l4-4H8l4 4z" fill="currentColor"/><path d="M12 4v12M4 20h16" stroke-linecap="round"/>
        </svg>
        Export CSV
      </button>
    {/if}
  </div>

  <!-- Main layout: sidebar + content -->
  <div style="display:grid;grid-template-columns:260px 1fr;gap:1.5rem;align-items:start;">

    <!-- Left: pipeline tracker (sticky) -->
    <div style="position:sticky;top:80px;">
      <PipelineTracker stages={$stages} />

      {#if $pipelineStatus === 'error' && $errorMessage}
        <div class="glass animate-slide-up" style="margin-top:1rem;padding:1rem;
          border-color:rgba(239,68,68,0.3)!important;background:rgba(239,68,68,0.06)!important;">
          <div style="font-size:0.75rem;color:var(--danger);font-weight:600;margin-bottom:0.3rem;">
            Pipeline error
          </div>
          <div style="font-size:0.78rem;color:rgba(255,255,255,0.6);line-height:1.5;">
            {$errorMessage}
          </div>
        </div>
      {/if}
    </div>

    <!-- Right: results stream in -->
    <div style="display:flex;flex-direction:column;gap:1.25rem;min-width:0;">

      <!-- Gene info card -->
      {#if $geneInfo}
        <GeneInfoCard gene={$geneInfo} snpsMasked={$snpsMasked} />
      {:else if $pipelineStatus === 'running'}
        <div class="glass shimmer" style="padding:1.25rem 1.5rem;height:88px;"></div>
      {/if}

      <!-- Sequence viewer -->
      {#if $geneInfo && $primersDesigned.length > 0}
        <SequenceViewer
          gene={$geneInfo}
          pairs={$primersDesigned}
          {activePairIndex}
        />
      {/if}

      <!-- Primer cards -->
      {#if $pipelineResult}
        <div style="margin-top:0.5rem;">
          <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:1rem;">
            <h2 style="margin:0;font-size:1rem;font-weight:700;color:#e2e8f0;">
              Primer Pairs
              <span style="font-size:0.75rem;color:var(--muted);font-weight:400;margin-left:0.5rem;">
                ({$pipelineResult.validated_pairs.length} results · ranked by score)
              </span>
            </h2>
          </div>
          <div style="display:flex;flex-direction:column;gap:0.75rem;">
            {#each $pipelineResult.validated_pairs as v, i}
              {@const pair = $pipelineResult.primer_pairs[v.pair_index] ?? $pipelineResult.primer_pairs[i]}
              {@const thermo = $thermoResults.get(v.pair_index)}
              {@const spec = $specificityResults.get(v.pair_index)}
              <PrimerCard
                validation={v}
                {pair}
                {thermo}
                specificity={spec}
                staggerClass={STAGGER[i] ?? 'stagger-5'}
                onHover={(idx) => { activePairIndex = idx; }}
              />
            {/each}
          </div>
        </div>

        {#if $pipelineResult.warnings.length > 0}
          <div class="glass animate-fade-in" style="padding:1rem 1.25rem;">
            <div style="font-size:0.72rem;color:var(--amber);font-weight:600;margin-bottom:0.4rem;">
              Pipeline warnings
            </div>
            {#each $pipelineResult.warnings as w}
              <div style="font-size:0.78rem;color:rgba(255,255,255,0.5);line-height:1.6;">⚠ {w}</div>
            {/each}
          </div>
        {/if}

      {:else if $pipelineStatus === 'running'}
        <div style="display:flex;align-items:center;justify-content:center;padding:4rem 2rem;
          color:var(--muted);font-size:0.85rem;gap:0.75rem;">
          <svg class="animate-spin-slow" width="18" height="18" viewBox="0 0 24 24" fill="none"
            stroke="var(--purple)" stroke-width="2">
            <path d="M12 2v4M12 18v4M4.93 4.93l2.83 2.83M16.24 16.24l2.83 2.83
              M2 12h4M18 12h4M4.93 19.07l2.83-2.83M16.24 7.76l2.83-2.83"/>
          </svg>
          Pipeline running…
        </div>
      {/if}
    </div>
  </div>
</div>

<style>
  .shimmer {
    background: linear-gradient(90deg,
      rgba(255,255,255,0.03) 25%,
      rgba(255,255,255,0.07) 50%,
      rgba(255,255,255,0.03) 75%);
    background-size: 200% 100%;
    animation: shimmer 1.5s infinite linear;
  }
  @keyframes shimmer {
    0%   { background-position: 200% 0; }
    100% { background-position: -200% 0; }
  }
</style>
