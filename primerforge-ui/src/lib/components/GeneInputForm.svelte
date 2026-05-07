<script lang="ts">
  import { goto } from '$app/navigation';

  let gene = $state('');
  let organism = $state('Homo sapiens');
  let mode = $state('standard');
  let productMin = $state(100);
  let productMax = $state(300);
  let numReturn = $state(5);
  let skipSpecificity = $state(false);
  let showAdvanced = $state(false);
  let loading = $state(false);

  const MODES = [
    { value: 'standard',  label: 'Standard PCR',    desc: 'General-purpose amplification' },
    { value: 'qpcr',      label: 'qPCR / TaqMan',   desc: 'Quantitative PCR with probe' },
    { value: 'rt_pcr',    label: 'RT-PCR',           desc: 'Exon-junction spanning' },
    { value: 'snp_aware', label: 'SNP-aware',        desc: 'Avoids polymorphic sites' },
  ];

  const EXAMPLE_GENES = ['BRCA1', 'TP53', 'EGFR', 'KRAS', 'PTEN'];

  function submit() {
    if (!gene.trim()) return;
    loading = true;
    const params = new URLSearchParams({
      gene: gene.trim(),
      organism,
      mode,
      product_min: String(productMin),
      product_max: String(productMax),
      num_return: String(numReturn),
      skip_specificity: String(skipSpecificity),
    });
    goto(`/design?${params}`);
  }

  function onKeydown(e: KeyboardEvent) {
    if (e.key === 'Enter') submit();
  }
</script>

<div class="form-wrap glass animate-slide-up" style="max-width:560px;width:100%;padding:2rem;">

  <!-- Header -->
  <div style="margin-bottom:1.5rem;">
    <p style="color:rgba(255,255,255,0.45);font-size:0.85rem;margin:0 0 0.35rem;">
      Enter a gene symbol, NCBI Gene ID, or RefSeq accession
    </p>
  </div>

  <!-- Gene input -->
  <div style="position:relative;margin-bottom:1rem;">
    <input
      type="text"
      class="pf-input"
      placeholder="e.g. BRCA1, TP53, NM_007294"
      bind:value={gene}
      onkeydown={onKeydown}
      style="padding-right:3rem;font-size:1.05rem;"
      autofocus
    />
    <!-- DNA icon -->
    <svg style="position:absolute;right:12px;top:50%;transform:translateY(-50%);opacity:0.3;"
      width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="#00d4ff" stroke-width="2">
      <path d="M3 3c6 0 12 4 12 9s-6 9-12 9"/>
      <path d="M21 21c-6 0-12-4-12-9s6-9 12-9"/>
      <path d="M3 9h18M3 15h18"/>
    </svg>
  </div>

  <!-- Example chips -->
  <div style="display:flex;gap:0.4rem;flex-wrap:wrap;margin-bottom:1.25rem;">
    {#each EXAMPLE_GENES as eg}
      <button
        class="example-chip"
        onclick={() => { gene = eg; }}
        type="button"
      >{eg}</button>
    {/each}
  </div>

  <!-- Mode selector -->
  <div style="margin-bottom:1rem;">
    <label style="display:block;font-size:0.78rem;color:var(--muted);margin-bottom:0.4rem;font-weight:500;
      letter-spacing:0.05em;text-transform:uppercase;">Design mode</label>
    <div style="display:grid;grid-template-columns:1fr 1fr;gap:0.5rem;">
      {#each MODES as m}
        <button
          type="button"
          class="mode-btn {mode === m.value ? 'mode-active' : ''}"
          onclick={() => mode = m.value}
        >
          <span style="font-weight:600;font-size:0.82rem;">{m.label}</span>
          <span style="font-size:0.7rem;opacity:0.55;">{m.desc}</span>
        </button>
      {/each}
    </div>
  </div>

  <!-- Advanced toggle -->
  <button
    type="button"
    onclick={() => showAdvanced = !showAdvanced}
    style="background:none;border:none;color:var(--teal);font-size:0.8rem;cursor:pointer;
      padding:0;margin-bottom:{showAdvanced ? '0.75rem' : '1.25rem'};display:flex;align-items:center;gap:0.3rem;"
  >
    <svg width="12" height="12" viewBox="0 0 12 12" fill="none" stroke="currentColor" stroke-width="2"
      style="transition:transform 0.2s;transform:rotate({showAdvanced ? 90 : 0}deg)">
      <path d="M4 2l4 4-4 4"/>
    </svg>
    Advanced options
  </button>

  {#if showAdvanced}
    <div class="animate-slide-up" style="margin-bottom:1.25rem;display:grid;gap:0.75rem;">
      <div style="display:grid;grid-template-columns:1fr 1fr;gap:0.75rem;">
        <div>
          <label style="font-size:0.75rem;color:var(--muted);display:block;margin-bottom:0.25rem;">
            Product min (bp)
          </label>
          <input type="number" class="pf-input" bind:value={productMin} min="50" max="500" style="font-size:0.9rem;"/>
        </div>
        <div>
          <label style="font-size:0.75rem;color:var(--muted);display:block;margin-bottom:0.25rem;">
            Product max (bp)
          </label>
          <input type="number" class="pf-input" bind:value={productMax} min="100" max="3000" style="font-size:0.9rem;"/>
        </div>
      </div>
      <div>
        <label style="font-size:0.75rem;color:var(--muted);display:block;margin-bottom:0.25rem;">
          Primer pairs to return
        </label>
        <select class="pf-select" bind:value={numReturn} style="width:100%;">
          {#each [3,5,8,10] as n}
            <option value={n}>{n} pairs</option>
          {/each}
        </select>
      </div>
      <label style="display:flex;align-items:center;gap:0.6rem;cursor:pointer;font-size:0.85rem;color:rgba(255,255,255,0.6);">
        <input type="checkbox" bind:checked={skipSpecificity}
          style="accent-color:var(--teal);width:15px;height:15px;cursor:pointer;"/>
        Skip BLAST specificity check (faster)
      </label>
    </div>
  {/if}

  <!-- Organism -->
  <div style="margin-bottom:1.5rem;">
    <label style="font-size:0.75rem;color:var(--muted);display:block;margin-bottom:0.25rem;
      letter-spacing:0.05em;text-transform:uppercase;font-weight:500;">Organism</label>
    <select class="pf-select" bind:value={organism} style="width:100%;">
      <option>Homo sapiens</option>
      <option>Mus musculus</option>
      <option>Rattus norvegicus</option>
      <option>Danio rerio</option>
      <option>Drosophila melanogaster</option>
    </select>
  </div>

  <!-- Submit -->
  <button
    type="button"
    class="pf-btn pf-btn-primary"
    onclick={submit}
    disabled={!gene.trim() || loading}
    style="width:100%;justify-content:center;padding:0.8rem;"
  >
    {#if loading}
      <svg class="animate-spin-slow" width="16" height="16" viewBox="0 0 24 24" fill="none"
        stroke="currentColor" stroke-width="2.5">
        <path d="M12 2v4M12 18v4M4.93 4.93l2.83 2.83M16.24 16.24l2.83 2.83"/>
      </svg>
      Launching pipeline…
    {:else}
      <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5">
        <path d="M5 12h14M12 5l7 7-7 7"/>
      </svg>
      Design Primers
    {/if}
  </button>
</div>

<style>
  .example-chip {
    background: rgba(0,212,255,0.08);
    border: 1px solid rgba(0,212,255,0.18);
    border-radius: 20px;
    color: #00d4ff;
    font-size: 0.75rem;
    font-weight: 500;
    padding: 0.2rem 0.7rem;
    cursor: pointer;
    transition: all 0.15s;
    font-family: var(--font-mono);
  }
  .example-chip:hover {
    background: rgba(0,212,255,0.18);
    box-shadow: 0 0 10px rgba(0,212,255,0.2);
  }

  .mode-btn {
    display: flex;
    flex-direction: column;
    gap: 2px;
    padding: 0.6rem 0.75rem;
    background: rgba(255,255,255,0.04);
    border: 1px solid var(--border);
    border-radius: 8px;
    color: rgba(255,255,255,0.6);
    cursor: pointer;
    text-align: left;
    transition: all 0.15s;
  }
  .mode-btn:hover { background: rgba(255,255,255,0.08); }
  .mode-active {
    background: rgba(0,212,255,0.1) !important;
    border-color: rgba(0,212,255,0.4) !important;
    color: #e2e8f0 !important;
    box-shadow: 0 0 12px rgba(0,212,255,0.12);
  }
</style>
