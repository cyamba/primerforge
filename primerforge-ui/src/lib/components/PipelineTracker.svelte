<script lang="ts">
  import type { Stage } from '$lib/types/pipeline';

  interface Props { stages: Stage[]; }
  let { stages }: Props = $props();

  function statusColor(status: Stage['status']) {
    return status === 'complete' ? 'var(--green)'
         : status === 'active'   ? 'var(--purple)'
         : status === 'error'    ? 'var(--danger)'
         : 'rgba(255,255,255,0.15)';
  }
</script>

<div class="glass" style="padding:1.25rem 1.5rem;min-width:240px;">
  <p style="font-size:0.7rem;text-transform:uppercase;letter-spacing:0.1em;
    color:var(--muted);margin:0 0 1.25rem;font-weight:600;">Pipeline</p>

  <div style="display:flex;flex-direction:column;gap:0;">
    {#each stages as stage, i}
      {@const color = statusColor(stage.status)}
      <div style="display:flex;gap:0.75rem;align-items:flex-start;">
        <!-- Node + connector -->
        <div style="display:flex;flex-direction:column;align-items:center;flex-shrink:0;">
          <!-- Dot -->
          <div style="
            width:22px;height:22px;border-radius:50%;
            border:2px solid {color};
            background:{stage.status === 'complete' ? color : 'transparent'};
            display:flex;align-items:center;justify-content:center;
            transition:all 0.3s;flex-shrink:0;
            {stage.status === 'active' ? 'animation:pulse-ring 1.4s ease infinite;' : ''}
          ">
            {#if stage.status === 'complete'}
              <svg width="11" height="11" viewBox="0 0 11 11" fill="none">
                <path d="M2 5.5l2.5 2.5L9 3" stroke="#050a14" stroke-width="2" stroke-linecap="round"/>
              </svg>
            {:else if stage.status === 'error'}
              <svg width="10" height="10" viewBox="0 0 10 10" fill="none">
                <path d="M2 2l6 6M8 2l-6 6" stroke="var(--danger)" stroke-width="1.8"/>
              </svg>
            {:else if stage.status === 'active'}
              <div style="width:6px;height:6px;border-radius:50%;background:var(--purple);
                animation:pulse-ring 1s ease infinite;"></div>
            {/if}
          </div>
          <!-- Connector line -->
          {#if i < stages.length - 1}
            <div style="
              width:2px;height:32px;flex-shrink:0;
              background:linear-gradient({color}, {statusColor(stages[i+1].status)});
              opacity:0.35;margin:2px 0;
            "></div>
          {/if}
        </div>

        <!-- Label + message -->
        <div style="padding-bottom:{i < stages.length - 1 ? '0' : '0'};padding-top:2px;min-height:36px;">
          <div style="font-size:0.82rem;font-weight:600;color:{
            stage.status === 'idle' ? 'rgba(255,255,255,0.3)' : '#e2e8f0'
          };transition:color 0.3s;">{stage.label}</div>
          <div style="font-size:0.72rem;color:{
            stage.status === 'error' ? 'var(--danger)' :
            stage.status === 'complete' ? 'rgba(0,255,136,0.7)' :
            stage.status === 'active' ? 'var(--purple)' : 'rgba(255,255,255,0.2)'
          };margin-top:1px;line-height:1.4;font-family:var(--font-mono);
          transition:color 0.3s;max-width:180px;word-break:break-word;">
            {stage.message}
          </div>
        </div>
      </div>
    {/each}
  </div>
</div>
