import { writable, derived } from 'svelte/store';
import type {
  PipelineStatus, Stage, StageId, GeneInfo,
  PrimerPairData, ThermoData, SpecificityData, PipelineResult,
} from '$lib/types/pipeline';

const STAGE_DEFS: Stage[] = [
  { id: 'gene_resolve',  label: 'Gene Resolution',     message: 'Waiting…', status: 'idle' },
  { id: 'snp_mask',      label: 'SNP Masking',          message: 'Waiting…', status: 'idle' },
  { id: 'primer_design', label: 'Primer Design',        message: 'Waiting…', status: 'idle' },
  { id: 'thermodynamics',label: 'Thermodynamics',       message: 'Waiting…', status: 'idle' },
  { id: 'specificity',   label: 'Specificity (BLAST+)', message: 'Waiting…', status: 'idle' },
  { id: 'ranking',       label: 'Ranking',              message: 'Waiting…', status: 'idle' },
];

export const pipelineStatus = writable<PipelineStatus>('idle');
export const stages = writable<Stage[]>(STAGE_DEFS.map(s => ({ ...s })));
export const geneInfo = writable<GeneInfo | null>(null);
export const snpsMasked = writable<number>(0);
export const primersDesigned = writable<PrimerPairData[]>([]);
export const thermoResults = writable<Map<number, ThermoData>>(new Map());
export const specificityResults = writable<Map<number, SpecificityData>>(new Map());
export const pipelineResult = writable<PipelineResult | null>(null);
export const errorMessage = writable<string | null>(null);

export const activeStageId = derived(stages, ($stages) =>
  $stages.find(s => s.status === 'active')?.id ?? null
);

export function resetPipeline() {
  pipelineStatus.set('idle');
  stages.set(STAGE_DEFS.map(s => ({ ...s })));
  geneInfo.set(null);
  snpsMasked.set(0);
  primersDesigned.set([]);
  thermoResults.set(new Map());
  specificityResults.set(new Map());
  pipelineResult.set(null);
  errorMessage.set(null);
}

export function setStageActive(id: StageId, message: string) {
  stages.update(ss => ss.map(s => s.id === id ? { ...s, status: 'active', message } : s));
}

export function setStageComplete(id: StageId, message: string) {
  stages.update(ss => ss.map(s => s.id === id ? { ...s, status: 'complete', message } : s));
}

export function setStageError(id: StageId, message: string) {
  stages.update(ss => ss.map(s => s.id === id ? { ...s, status: 'error', message } : s));
}
