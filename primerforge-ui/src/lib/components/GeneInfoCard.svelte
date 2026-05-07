<script lang="ts">
  import type { GeneInfo } from '$lib/types/pipeline';

  interface Props { gene: GeneInfo; snpsMasked: number; }
  let { gene, snpsMasked }: Props = $props();
</script>

<div class="glass animate-slide-up" style="padding:1.25rem 1.5rem;">
  <div style="display:flex;align-items:flex-start;justify-content:space-between;gap:1rem;flex-wrap:wrap;">
    <!-- Left: symbol + name -->
    <div>
      <div style="display:flex;align-items:center;gap:0.6rem;margin-bottom:0.25rem;">
        <span class="glow-teal" style="font-size:1.5rem;font-weight:700;font-family:var(--font-mono);">
          {gene.symbol}
        </span>
        <span style="font-size:0.72rem;background:rgba(0,212,255,0.1);border:1px solid rgba(0,212,255,0.2);
          border-radius:4px;padding:0.1rem 0.5rem;color:var(--teal);font-family:var(--font-mono);">
          {gene.accession}
        </span>
      </div>
      <div style="font-size:0.82rem;color:rgba(255,255,255,0.5);">{gene.name}</div>
      <div style="font-size:0.75rem;color:rgba(255,255,255,0.3);margin-top:0.15rem;font-style:italic;">
        {gene.organism}
      </div>
    </div>

    <!-- Right: stats -->
    <div style="display:flex;gap:1.25rem;flex-wrap:wrap;">
      {#each [
        { label: 'Length', value: `${gene.sequence_length.toLocaleString()} nt`, color: 'var(--teal)' },
        { label: 'Exons', value: gene.exon_count, color: 'var(--purple)' },
        { label: 'Junctions', value: gene.exon_junction_positions.length, color: 'var(--green)' },
        { label: 'SNPs masked', value: snpsMasked, color: 'var(--amber)' },
      ] as stat}
        <div style="text-align:right;">
          <div style="font-size:1.1rem;font-weight:700;font-family:var(--font-mono);color:{stat.color};">
            {stat.value}
          </div>
          <div style="font-size:0.68rem;color:var(--muted);text-transform:uppercase;letter-spacing:0.06em;">
            {stat.label}
          </div>
        </div>
      {/each}
    </div>
  </div>

  <!-- Gene ID tag -->
  <div style="margin-top:0.75rem;padding-top:0.75rem;border-top:1px solid var(--border);
    font-size:0.72rem;color:var(--muted);font-family:var(--font-mono);">
    NCBI Gene ID: {gene.gene_id}
  </div>
</div>
