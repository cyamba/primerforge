import {
  pipelineStatus, stages,
  geneInfo, snpsMasked, primersDesigned,
  thermoResults, specificityResults, pipelineResult, errorMessage,
  setStageActive, setStageComplete, setStageError, resetPipeline,
} from '$lib/stores/pipeline';
import type { StageId, ThermoData, SpecificityData } from '$lib/types/pipeline';

const API_BASE = import.meta.env.VITE_API_BASE ?? 'http://localhost:8000';

export async function startPipeline(params: URLSearchParams) {
  resetPipeline();
  pipelineStatus.set('running');

  const body = {
    gene: params.get('gene') ?? '',
    organism: params.get('organism') ?? 'Homo sapiens',
    mode: params.get('mode') ?? 'standard',
    product_size_min: Number(params.get('product_min') ?? 100),
    product_size_max: Number(params.get('product_max') ?? 300),
    num_return: Number(params.get('num_return') ?? 5),
    skip_specificity: params.get('skip_specificity') === 'true',
  };

  let response: Response;
  try {
    response = await fetch(`${API_BASE}/api/v1/stream/design-and-validate`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Accept: 'text/event-stream' },
      body: JSON.stringify(body),
    });
  } catch (err) {
    pipelineStatus.set('error');
    errorMessage.set(`Cannot reach backend at ${API_BASE}. Is the FastAPI server running?`);
    return;
  }

  if (!response.ok || !response.body) {
    pipelineStatus.set('error');
    errorMessage.set(`Server error: ${response.status}`);
    return;
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = '';

  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });

    const chunks = buffer.split('\n\n');
    buffer = chunks.pop() ?? '';

    for (const chunk of chunks) {
      if (!chunk.trim()) continue;
      const eventLine = chunk.split('\n').find(l => l.startsWith('event:'));
      const dataLine  = chunk.split('\n').find(l => l.startsWith('data:'));
      if (!eventLine || !dataLine) continue;

      const event = eventLine.slice(6).trim();
      let data: Record<string, unknown>;
      try {
        data = JSON.parse(dataLine.slice(5).trim());
      } catch {
        continue;
      }

      handleEvent(event, data);
    }
  }
}

function handleEvent(event: string, data: Record<string, unknown>) {
  switch (event) {
    case 'stage_start': {
      const id = data.stage as StageId;
      setStageActive(id, data.message as string);
      break;
    }

    case 'gene_resolved': {
      geneInfo.set({
        symbol: data.symbol as string,
        name: data.name as string,
        gene_id: data.gene_id as number,
        organism: data.organism as string,
        accession: data.accession as string,
        sequence_length: data.sequence_length as number,
        exon_count: data.exon_count as number,
        exon_junction_positions: data.exon_junction_positions as number[],
      });
      setStageComplete('gene_resolve',
        `${data.symbol} · ${data.accession} · ${data.sequence_length} nt · ${data.exon_count} exons`);
      break;
    }

    case 'snps_masked': {
      snpsMasked.set(data.masked_count as number);
      const msg = data.warning
        ? `SNP masking skipped: ${data.warning}`
        : `${data.masked_count} positions masked (MAF ≥ 1%)`;
      setStageComplete('snp_mask', msg);
      break;
    }

    case 'primers_designed': {
      primersDesigned.set(data.pairs as never[]);
      setStageComplete('primer_design',
        `${data.pair_count} pairs designed · ${data.mode} mode`);
      break;
    }

    case 'thermo_done': {
      const map = new Map<number, ThermoData>();
      for (const t of data.results as ThermoData[]) {
        map.set(t.pair_index, t);
      }
      thermoResults.set(map);
      setStageComplete('thermodynamics',
        `Tm, ΔG, dimers calculated for ${map.size} pairs`);
      break;
    }

    case 'pair_specificity': {
      specificityResults.update(m => {
        m.set(data.pair_index as number, data as unknown as SpecificityData);
        return new Map(m);
      });
      // Mark complete when last pair checked
      if ((data.checked as number) === (data.total as number)) {
        setStageComplete('specificity', `${data.total} pairs checked`);
      } else {
        setStageActive('specificity',
          `Checking pair ${data.checked}/${data.total}…`);
      }
      break;
    }

    case 'complete': {
      pipelineResult.set(data as never);
      setStageComplete('ranking',
        `${(data.validated_pairs as unknown[]).length} pairs ranked`);
      pipelineStatus.set('complete');
      break;
    }

    case 'error': {
      const stageId = data.stage as StageId | 'unknown';
      if (stageId !== 'unknown') {
        setStageError(stageId as StageId, data.message as string);
      }
      errorMessage.set(data.message as string);
      pipelineStatus.set('error');
      break;
    }
  }
}
