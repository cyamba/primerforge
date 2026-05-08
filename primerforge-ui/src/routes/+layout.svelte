<script lang="ts">
  import './layout.css';
  import NeuralBackground from '$lib/components/NeuralBackground.svelte';

  let { children } = $props();
</script>

<svelte:head>
  <title>PrimerForge</title>
  <meta name="description" content="AI-native PCR primer design platform" />
</svelte:head>

<NeuralBackground />

<div style="position:relative;z-index:1;min-height:100vh;display:flex;flex-direction:column;">
  <!-- Nav -->
  <header style="
    display:flex;align-items:center;justify-content:space-between;
    padding:1rem 2rem;border-bottom:1px solid rgba(255,255,255,0.06);
    background:rgba(5,10,20,0.7);backdrop-filter:blur(16px);
    position:sticky;top:0;z-index:10;
  ">
    <a href="/" style="display:flex;align-items:center;gap:0.6rem;text-decoration:none;">
      <svg width="28" height="28" viewBox="0 0 28 28" fill="none">
        <circle cx="14" cy="14" r="13" stroke="#00d4ff" stroke-width="1.5" opacity="0.6"/>
        <path d="M7 14c2-4 4-6 7-6s5 2 7 6c-2 4-4 6-7 6s-5-2-7-6z" stroke="#00d4ff" stroke-width="1.5" fill="none"/>
        <circle cx="14" cy="14" r="2.5" fill="#00d4ff" opacity="0.9"/>
        <path d="M14 8v2M14 18v2M8 14h2M18 14h2" stroke="#00d4ff" stroke-width="1" opacity="0.5"/>
      </svg>
      <span style="font-weight:700;font-size:1.1rem;letter-spacing:-0.02em;">
        <span style="color:#00d4ff;">Primer</span><span style="color:#e2e8f0;">Forge</span>
      </span>
    </a>

    <nav style="display:flex;gap:1.5rem;align-items:center;">
      <a href="/" style="color:rgba(255,255,255,0.55);font-size:0.85rem;text-decoration:none;
        transition:color 0.2s;"
        onmouseover={(e) => (e.currentTarget as HTMLElement).style.color='#00d4ff'}
        onmouseout={(e) => (e.currentTarget as HTMLElement).style.color='rgba(255,255,255,0.55)'}>
        Design
      </a>
    </nav>
  </header>

  <!-- Page content -->
  <main style="flex:1;">
    {@render children()}
  </main>

  <footer style="text-align:center;padding:1.5rem;font-size:0.75rem;color:rgba(255,255,255,0.2);
    border-top:1px solid rgba(255,255,255,0.04);">
    PrimerForge · YambaCode AB · Powered by NCBI, Primer3, BLAST+
  </footer>
</div>

<!-- Bottom-left YambaCode branding -->
<div style="
  position:fixed;bottom:1.25rem;left:1.25rem;z-index:20;
  display:flex;align-items:center;gap:0.5rem;
  pointer-events:none;
">
  <img
    src="/YambaCodeLogo.jpeg"
    alt="YambaCode"
    style="width:44px;height:44px;border-radius:8px;object-fit:cover;opacity:0.85;"
  />
  <span style="font-size:0.65rem;color:rgba(255,255,255,0.4);line-height:1.3;white-space:nowrap;">
    Created by CY<br>at YambaCode
  </span>
</div>
