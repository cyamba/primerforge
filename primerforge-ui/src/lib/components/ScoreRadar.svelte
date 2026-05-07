<script lang="ts">
  import { onMount } from 'svelte';
  import * as d3 from 'd3';
  import type { QualityVerdict } from '$lib/types/pipeline';

  interface Props { verdicts: QualityVerdict[]; score: number; }
  let { verdicts, score }: Props = $props();

  let svgEl: SVGSVGElement;
  const SIZE = 180;
  const CX = SIZE / 2;
  const CY = SIZE / 2;
  const R = 70;

  const AXES = [
    'specificity', 'tm_range', 'tm_difference', 'gc_content',
    'hairpin', 'dimer',
  ];
  const AXIS_LABELS: Record<string, string> = {
    specificity: 'Specificity', tm_range: 'Tm Range',
    tm_difference: 'ΔTm', gc_content: 'GC%',
    hairpin: 'Hairpin', dimer: 'Dimer',
  };

  function verdictValue(axis: string): number {
    const v = verdicts.find(v => v.criterion === axis);
    return v ? (v.passed ? Math.min(1, (v.weight + 0.5)) : 0.3) : 0;
  }

  function polarToXY(angle: number, r: number) {
    return { x: CX + r * Math.sin(angle), y: CY - r * Math.cos(angle) };
  }

  onMount(() => {
    const svg = d3.select(svgEl);
    const n = AXES.length;
    const step = (2 * Math.PI) / n;

    // Grid rings
    for (const frac of [0.25, 0.5, 0.75, 1]) {
      const pts = AXES.map((_, i) => {
        const p = polarToXY(i * step, R * frac);
        return `${p.x},${p.y}`;
      });
      svg.append('polygon')
        .attr('points', pts.join(' '))
        .attr('fill', 'none')
        .attr('stroke', 'rgba(255,255,255,0.06)')
        .attr('stroke-width', 1);
    }

    // Axis lines
    AXES.forEach((_, i) => {
      const end = polarToXY(i * step, R);
      svg.append('line')
        .attr('x1', CX).attr('y1', CY)
        .attr('x2', end.x).attr('y2', end.y)
        .attr('stroke', 'rgba(255,255,255,0.08)')
        .attr('stroke-width', 1);
    });

    // Data polygon
    const dataPoints = AXES.map((axis, i) => polarToXY(i * step, R * verdictValue(axis)));
    const polyStr = dataPoints.map(p => `${p.x},${p.y}`).join(' ');

    const poly = svg.append('polygon')
      .attr('points', polyStr)
      .attr('fill', 'rgba(0,212,255,0.12)')
      .attr('stroke', 'rgba(0,212,255,0.8)')
      .attr('stroke-width', 1.5)
      .attr('stroke-dasharray', function() {
        return (this as SVGPolygonElement).getTotalLength?.() ?? 999;
      })
      .attr('stroke-dashoffset', function() {
        return (this as SVGPolygonElement).getTotalLength?.() ?? 999;
      });

    poly.transition().duration(900).ease(d3.easeCubicOut)
      .attr('stroke-dashoffset', 0);

    // Axis labels
    AXES.forEach((axis, i) => {
      const angle = i * step;
      const labelR = R + 18;
      const pos = polarToXY(angle, labelR);
      svg.append('text')
        .attr('x', pos.x)
        .attr('y', pos.y + 4)
        .attr('text-anchor', 'middle')
        .attr('font-size', '9')
        .attr('font-family', 'Inter, sans-serif')
        .attr('fill', 'rgba(255,255,255,0.4)')
        .text(AXIS_LABELS[axis] ?? axis);
    });

    // Score badge
    svg.append('text')
      .attr('x', CX).attr('y', CY + 5)
      .attr('text-anchor', 'middle')
      .attr('font-size', '18')
      .attr('font-weight', '700')
      .attr('font-family', 'JetBrains Mono, monospace')
      .attr('fill', score >= 80 ? '#00ff88' : score >= 50 ? '#f59e0b' : '#ef4444')
      .text(Math.round(score));

    svg.append('text')
      .attr('x', CX).attr('y', CY + 16)
      .attr('text-anchor', 'middle')
      .attr('font-size', '7')
      .attr('font-family', 'Inter, sans-serif')
      .attr('fill', 'rgba(255,255,255,0.3)')
      .text('score');
  });
</script>

<svg bind:this={svgEl} width={SIZE} height={SIZE} style="display:block;"></svg>
