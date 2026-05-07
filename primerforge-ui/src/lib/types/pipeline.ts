export type PipelineStatus = 'idle' | 'running' | 'complete' | 'error';

export type StageId =
  | 'gene_resolve'
  | 'snp_mask'
  | 'primer_design'
  | 'thermodynamics'
  | 'specificity'
  | 'ranking';

export type StageStatus = 'idle' | 'active' | 'complete' | 'error';

export interface Stage {
  id: StageId;
  label: string;
  message: string;
  status: StageStatus;
}

export interface GeneInfo {
  symbol: string;
  name: string;
  gene_id: number;
  organism: string;
  accession: string;
  sequence_length: number;
  exon_count: number;
  exon_junction_positions: number[];
  sequence?: string;
}

export interface PrimerPairData {
  forward_sequence: string;
  forward_start: number;
  forward_length: number;
  forward_tm: number;
  forward_gc: number;
  reverse_sequence: string;
  reverse_start: number;
  reverse_length: number;
  reverse_tm: number;
  reverse_gc: number;
  product_size: number;
  spans_exon_junction: boolean;
  probe_sequence?: string;
  probe_tm?: number;
  probe_gc?: number;
}

export interface ThermoData {
  pair_index: number;
  forward_tm: number;
  reverse_tm: number;
  tm_difference: number;
  forward_gc: number;
  reverse_gc: number;
  forward_hairpin_tm: number;
  reverse_hairpin_tm: number;
  pair_dimer_tm: number;
  thermo_score: number;
}

export interface SpecificityData {
  pair_index: number;
  off_target_count: number;
  is_specific: boolean | null;
  specificity_score: number | null;
  checked: number;
  total: number;
  warning?: string;
}

export interface QualityVerdict {
  criterion: string;
  passed: boolean;
  value: number | string;
  threshold: string;
  weight: number;
}

export interface ValidationResult {
  pair_index: number;
  overall_score: number;
  rank: number;
  verdicts: QualityVerdict[];
  passed: boolean;
  warnings: string[];
}

export interface PipelineResult {
  gene_symbol: string;
  gene_id: number;
  organism: string;
  transcript_accession: string;
  mode: string;
  validated_pairs: ValidationResult[];
  primer_pairs: PrimerPairData[];
  snps_masked: number;
  warnings: string[];
}
