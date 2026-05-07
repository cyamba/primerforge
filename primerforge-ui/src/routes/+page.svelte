<script lang="ts">
  import GeneInputForm from '$lib/components/GeneInputForm.svelte';
</script>

<div style="
  min-height: calc(100vh - 120px);
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  padding: 3rem 1.5rem;
  gap: 2.5rem;
">
  <!-- Hero -->
  <div class="animate-fade-in" style="text-align:center;max-width:600px;">
    <!-- Animated DNA ring -->
    <div style="margin-bottom:1.5rem;display:flex;justify-content:center;">
      <div style="
        width:80px;height:80px;border-radius:50%;
        background:radial-gradient(circle at 40% 40%, rgba(0,212,255,0.15), transparent);
        border:1px solid rgba(0,212,255,0.25);
        display:flex;align-items:center;justify-content:center;
        box-shadow:0 0 40px rgba(0,212,255,0.12);
        animation:pulse-ring 2.5s ease infinite;
      ">
        <svg width="36" height="36" viewBox="0 0 36 36" fill="none">
          <path d="M6 6c8 0 14 5 14 12S14 30 6 30" stroke="#00d4ff" stroke-width="2" fill="none" opacity="0.8"/>
          <path d="M30 30c-8 0-14-5-14-12S22 6 30 6" stroke="#00ff88" stroke-width="2" fill="none" opacity="0.8"/>
          <path d="M6 14h24M6 22h24" stroke="rgba(0,212,255,0.4)" stroke-width="1.5"/>
          <circle cx="18" cy="18" r="2.5" fill="#00d4ff" opacity="0.9"/>
        </svg>
      </div>
    </div>

    <h1 style="
      font-size:clamp(2rem,5vw,3.2rem);font-weight:700;
      margin:0 0 0.75rem;letter-spacing:-0.03em;line-height:1.15;
    ">
      <span style="color:#fff;">Precision</span>
      <span class="glow-teal"> Primer</span>
      <span style="color:#fff;"> Design</span>
    </h1>
    <p style="
      color:rgba(255,255,255,0.5);font-size:1rem;margin:0;line-height:1.6;
      max-width:460px;margin-inline:auto;
    ">
      Enter a gene symbol and watch the AI pipeline design, validate, and rank
      your PCR primers in real time — powered by NCBI, Primer3, and BLAST+.
    </p>
  </div>

  <!-- Form -->
  <GeneInputForm />

  <!-- Feature row -->
  <div class="animate-fade-in" style="
    display:flex;gap:2rem;flex-wrap:wrap;justify-content:center;
    max-width:600px;animation-delay:0.3s;
  ">
    {#each [
      { icon: '⬡', label: 'SNP masking', color: 'var(--purple)' },
      { icon: '⚡', label: 'Primer3 engine', color: 'var(--teal)' },
      { icon: '🎯', label: 'BLAST specificity', color: 'var(--green)' },
      { icon: '📊', label: 'Multi-criteria ranking', color: 'var(--amber)' },
    ] as feat}
      <div style="display:flex;align-items:center;gap:0.4rem;font-size:0.78rem;color:rgba(255,255,255,0.4);">
        <span style="font-size:1rem;">{feat.icon}</span>
        {feat.label}
      </div>
    {/each}
  </div>
</div>
