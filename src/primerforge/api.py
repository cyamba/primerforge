"""PrimerForge FastAPI HTTP API -- mirrors MCP tools as REST endpoints."""

import json
from contextlib import asynccontextmanager

import structlog
import uvicorn
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from primerforge.core.gene_resolver import resolve_gene
from primerforge.core.pipeline import design_and_validate
from primerforge.core.primer_designer import design_primers
from primerforge.core.snp_fetcher import fetch_and_mask
from primerforge.core.specificity import check_specificity
from primerforge.core.thermodynamics import analyze_thermodynamics
from primerforge.core.validator import validate_and_rank
from primerforge.exceptions import GeneNotFoundError, PrimerForgeError
from primerforge.models.blast import PipelineResult, SpecificityResult, ThermoResult, ValidationResult
from primerforge.models.config import settings
from primerforge.models.gene import GeneResult, SNPMaskResult
from primerforge.models.primer import DesignMode, DesignRequest, DesignResult, Oligo, OligoType, PrimerPair
from primerforge.utils import ncbi_client
from primerforge.utils.logging import configure_logging

logger = structlog.get_logger()


@asynccontextmanager
async def lifespan(app: FastAPI):
    configure_logging()
    logger.info("primerforge_api_starting", host=settings.api_host, port=settings.api_port)
    yield
    await ncbi_client.aclose()  # release the shared httpx connection pool
    logger.info("primerforge_api_stopping")


app = FastAPI(
    title="PrimerForge",
    description="AI-native PCR primer design platform by YambaCode AB",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_origin_regex=settings.cors_origin_regex or None,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


# --- Request models ---

class ResolveGeneRequest(BaseModel):
    gene: str = Field(..., description="Gene symbol, NCBI Gene ID, or RefSeq accession")
    organism: str = Field("Homo sapiens", description="Organism name")
    transcript_variant: str | None = Field(None, description="Specific transcript accession")


class FetchSNPsRequest(BaseModel):
    sequence: str = Field(..., description="mRNA sequence")
    accession: str = Field(..., description="RefSeq accession")
    maf_threshold: float = Field(0.01, description="Minimum MAF")


class DesignPrimersRequest(BaseModel):
    sequence: str = Field(..., description="Template sequence")
    mode: str = Field("standard", description="Design mode")
    product_size_min: int = Field(100)
    product_size_max: int = Field(300)
    num_return: int = Field(5)
    masked_sequence: str | None = Field(None)
    exon_junctions: list[int] = Field(default_factory=list)


class CheckSpecificityRequest(BaseModel):
    forward_sequence: str
    reverse_sequence: str
    organism: str = Field("Homo sapiens")
    expected_product_size: int = Field(200)


class AnalyzeThermoRequest(BaseModel):
    forward_sequence: str
    reverse_sequence: str
    probe_sequence: str | None = None


class PrimerPairInput(BaseModel):
    forward_sequence: str
    reverse_sequence: str
    product_size: int = 200


class ValidateRequest(BaseModel):
    primer_pairs: list[PrimerPairInput]
    mode: str = "standard"


class PipelineRequest(BaseModel):
    gene: str = Field(..., description="Gene symbol, ID, or accession")
    organism: str = Field("Homo sapiens")
    mode: str = Field("standard")
    product_size_min: int = Field(100)
    product_size_max: int = Field(300)
    num_return: int = Field(5)
    skip_specificity: bool = Field(False)
    transcript_variant: str | None = None


# --- Helper ---

def _calc_gc(seq: str) -> float:
    seq = seq.upper()
    gc = sum(1 for c in seq if c in "GC")
    return round(gc / len(seq) * 100, 1) if seq else 0.0


def _make_pair(fwd: str, rev: str, size: int, probe: str | None = None) -> PrimerPair:
    f = Oligo(sequence=fwd.upper(), oligo_type=OligoType.FORWARD, start=0, length=len(fwd), tm=0.0, gc_percent=_calc_gc(fwd))
    r = Oligo(sequence=rev.upper(), oligo_type=OligoType.REVERSE, start=size, length=len(rev), tm=0.0, gc_percent=_calc_gc(rev))
    p = None
    if probe:
        p = Oligo(sequence=probe.upper(), oligo_type=OligoType.PROBE, start=len(fwd), length=len(probe), tm=0.0, gc_percent=_calc_gc(probe))
    return PrimerPair(forward=f, reverse=r, probe=p, product_size=size)


# --- Endpoints ---

@app.get("/health")
async def health():
    return {"status": "ok", "version": "0.1.0", "service": "primerforge"}


@app.post("/api/v1/resolve-gene", response_model=GeneResult)
async def api_resolve_gene(req: ResolveGeneRequest):
    try:
        return await resolve_gene(req.gene, req.organism, req.transcript_variant)
    except GeneNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except PrimerForgeError as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/v1/fetch-snps", response_model=SNPMaskResult)
async def api_fetch_snps(req: FetchSNPsRequest):
    try:
        return await fetch_and_mask(req.sequence, req.accession, maf_threshold=req.maf_threshold)
    except PrimerForgeError as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/v1/design-primers", response_model=DesignResult)
async def api_design_primers(req: DesignPrimersRequest):
    try:
        mode = DesignMode(req.mode)
        dr = DesignRequest(
            sequence=req.sequence,
            mode=mode,
            product_size_range=(req.product_size_min, req.product_size_max),
            num_return=req.num_return,
            masked_sequence=req.masked_sequence,
            exon_junctions=req.exon_junctions,
        )
        return design_primers(dr)
    except PrimerForgeError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/api/v1/check-specificity", response_model=SpecificityResult)
async def api_check_specificity(req: CheckSpecificityRequest):
    try:
        pair = _make_pair(req.forward_sequence, req.reverse_sequence, req.expected_product_size)
        return await check_specificity(pair, req.organism)
    except PrimerForgeError as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/v1/analyze-thermo", response_model=ThermoResult)
async def api_analyze_thermo(req: AnalyzeThermoRequest):
    try:
        pair = _make_pair(req.forward_sequence, req.reverse_sequence, 200, req.probe_sequence)
        return analyze_thermodynamics(pair)
    except PrimerForgeError as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/v1/validate-and-rank", response_model=list[ValidationResult])
async def api_validate_and_rank(req: ValidateRequest):
    try:
        pairs = [_make_pair(p.forward_sequence, p.reverse_sequence, p.product_size) for p in req.primer_pairs]
        thermos = [analyze_thermodynamics(p) for p in pairs]
        mode = DesignMode(req.mode)
        return validate_and_rank(pairs, thermos, [None] * len(pairs), mode)
    except PrimerForgeError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/api/v1/design-and-validate", response_model=PipelineResult)
async def api_design_and_validate(req: PipelineRequest):
    try:
        mode = DesignMode(req.mode)
        return await design_and_validate(
            gene=req.gene,
            organism=req.organism,
            mode=mode,
            product_size_range=(req.product_size_min, req.product_size_max),
            num_return=req.num_return,
            skip_specificity=req.skip_specificity,
            transcript_variant=req.transcript_variant,
        )
    except GeneNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except PrimerForgeError as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/v1/stream/design-and-validate")
async def stream_design_and_validate(req: PipelineRequest):
    """Server-Sent Events endpoint that emits one JSON event per pipeline stage."""

    async def event_generator():
        def emit(event: str, data: dict) -> str:
            return f"event: {event}\ndata: {json.dumps(data)}\n\n"

        try:
            organism = req.organism or settings.default_organism
            mode = DesignMode(req.mode)
            product_size_range = (req.product_size_min, req.product_size_max)
            tm_range = (settings.default_tm_min, settings.default_tm_opt, settings.default_tm_max)
            warnings: list[str] = []

            # Stage 1: Gene resolution
            yield emit("stage_start", {"stage": "gene_resolve", "message": f"Resolving gene: {req.gene}…"})
            try:
                gene_result = await resolve_gene(req.gene, organism, req.transcript_variant)
            except GeneNotFoundError as e:
                yield emit("error", {"stage": "gene_resolve", "message": str(e)})
                return
            except Exception as e:
                yield emit("error", {"stage": "gene_resolve", "message": f"Gene resolution failed: {e}"})
                return

            yield emit("gene_resolved", {
                "symbol": gene_result.symbol,
                "name": gene_result.name,
                "gene_id": gene_result.gene_id,
                "organism": gene_result.organism,
                "accession": gene_result.transcript.accession,
                "sequence_length": len(gene_result.sequence),
                "exon_count": len(gene_result.transcript.exons),
                "exon_junction_positions": gene_result.exon_junction_positions,
            })

            # Stage 2: SNP masking
            masked_sequence = None
            snps_masked = 0
            if mode in (DesignMode.SNP_AWARE, DesignMode.QPCR):
                yield emit("stage_start", {"stage": "snp_mask", "message": "Fetching SNPs from dbSNP…"})
                try:
                    mask_result = await fetch_and_mask(
                        sequence=gene_result.sequence,
                        accession=gene_result.transcript.accession,
                    )
                    masked_sequence = mask_result.masked_sequence
                    snps_masked = len(mask_result.masked_positions)
                    snp_event = {
                        "snp_count": len(mask_result.snps),
                        "masked_positions": mask_result.masked_positions,
                        "masked_count": snps_masked,
                    }
                    if mask_result.warning:
                        snp_event["warning"] = mask_result.warning
                        warnings.append(mask_result.warning)
                    yield emit("snps_masked", snp_event)
                except Exception as e:
                    warnings.append(f"SNP masking failed: {e}")
                    yield emit("snps_masked", {"snp_count": 0, "masked_positions": [], "masked_count": 0, "warning": str(e)})

            # Stage 3: Primer design
            yield emit("stage_start", {"stage": "primer_design", "message": f"Designing primers via Primer3 (mode: {req.mode})…"})
            design_request = DesignRequest(
                sequence=gene_result.sequence,
                mode=mode,
                product_size_range=product_size_range,
                tm_range=tm_range,
                num_return=req.num_return,
                masked_sequence=masked_sequence,
                exon_junctions=gene_result.exon_junction_positions,
                pick_probe=(mode == DesignMode.QPCR),
            )
            try:
                design_result = design_primers(design_request)
                warnings.extend(design_result.warnings)
            except PrimerForgeError as e:
                yield emit("error", {"stage": "primer_design", "message": str(e)})
                return

            pairs_data = []
            for pair in design_result.pairs:
                entry: dict = {
                    "forward_sequence": pair.forward.sequence,
                    "forward_start": pair.forward.start,
                    "forward_length": pair.forward.length,
                    "forward_tm": pair.forward.tm,
                    "forward_gc": pair.forward.gc_percent,
                    "reverse_sequence": pair.reverse.sequence,
                    "reverse_start": pair.reverse.start,
                    "reverse_length": pair.reverse.length,
                    "reverse_tm": pair.reverse.tm,
                    "reverse_gc": pair.reverse.gc_percent,
                    "product_size": pair.product_size,
                    "spans_exon_junction": pair.spans_exon_junction,
                }
                if pair.probe:
                    entry["probe_sequence"] = pair.probe.sequence
                    entry["probe_tm"] = pair.probe.tm
                    entry["probe_gc"] = pair.probe.gc_percent
                pairs_data.append(entry)

            yield emit("primers_designed", {
                "pair_count": len(design_result.pairs),
                "mode": mode.value,
                "template_length": design_result.template_length,
                "pairs": pairs_data,
                "warnings": design_result.warnings,
            })

            # Stage 4: Thermodynamic analysis
            yield emit("stage_start", {"stage": "thermodynamics", "message": "Calculating Tm, ΔG, dimers, hairpins…"})
            thermo_results = [analyze_thermodynamics(pair) for pair in design_result.pairs]
            yield emit("thermo_done", {
                "results": [
                    {
                        "pair_index": i,
                        "forward_tm": t.forward_tm,
                        "reverse_tm": t.reverse_tm,
                        "tm_difference": t.tm_difference,
                        "forward_gc": t.forward_gc,
                        "reverse_gc": t.reverse_gc,
                        "forward_hairpin_tm": t.forward_hairpin_tm,
                        "reverse_hairpin_tm": t.reverse_hairpin_tm,
                        "pair_dimer_tm": t.pair_dimer_tm,
                        "thermo_score": t.thermo_score,
                    }
                    for i, t in enumerate(thermo_results)
                ]
            })

            # Stage 5: Specificity checking
            specificity_results = []
            if not req.skip_specificity:
                yield emit("stage_start", {"stage": "specificity", "message": f"Checking specificity via BLAST+ (0 / {len(design_result.pairs)} pairs)…"})
                for i, pair in enumerate(design_result.pairs):
                    try:
                        spec = await check_specificity(pair, organism)
                        specificity_results.append(spec)
                        yield emit("pair_specificity", {
                            "pair_index": i,
                            "off_target_count": spec.off_target_count,
                            "is_specific": spec.is_specific,
                            "specificity_score": spec.specificity_score,
                            "specificity_checked": spec.checked,  # False = BLAST not run
                            "checked": i + 1,  # progress counter (pairs processed)
                            "total": len(design_result.pairs),
                        })
                    except Exception as e:
                        warnings.append(f"Specificity check failed for pair {i}: {e}")
                        specificity_results.append(None)
                        yield emit("pair_specificity", {
                            "pair_index": i,
                            "off_target_count": 0,
                            "is_specific": None,
                            "specificity_score": None,
                            "specificity_checked": False,
                            "warning": str(e),
                            "checked": i + 1,
                            "total": len(design_result.pairs),
                        })
            else:
                specificity_results = [None] * len(design_result.pairs)
                warnings.append("Specificity check skipped")

            # Stage 6: Validate and rank
            yield emit("stage_start", {"stage": "ranking", "message": "Ranking primer pairs…"})
            target_size = (product_size_range[0] + product_size_range[1]) // 2
            validated = validate_and_rank(
                pairs=design_result.pairs,
                thermo_results=thermo_results,
                specificity_results=specificity_results,
                mode=mode,
                target_product_size=target_size,
            )

            # Build export data
            primer_pairs_export = []
            for i, pair in enumerate(design_result.pairs):
                entry = {
                    "rank": next((v.rank for v in validated if v.pair_index == i), i + 1),
                    "forward_sequence": pair.forward.sequence,
                    "forward_tm": round(pair.forward.tm, 1),
                    "forward_gc": round(pair.forward.gc_percent, 1),
                    "forward_start": pair.forward.start,
                    "forward_length": pair.forward.length,
                    "reverse_sequence": pair.reverse.sequence,
                    "reverse_tm": round(pair.reverse.tm, 1),
                    "reverse_gc": round(pair.reverse.gc_percent, 1),
                    "reverse_start": pair.reverse.start,
                    "reverse_length": pair.reverse.length,
                    "product_size": pair.product_size,
                    "spans_exon_junction": pair.spans_exon_junction,
                }
                if pair.probe:
                    entry["probe_sequence"] = pair.probe.sequence
                    entry["probe_tm"] = round(pair.probe.tm, 1)
                    entry["probe_gc"] = round(pair.probe.gc_percent, 1)
                primer_pairs_export.append(entry)
            primer_pairs_export.sort(key=lambda x: x["rank"])

            result = PipelineResult(
                gene_symbol=gene_result.symbol,
                gene_id=gene_result.gene_id,
                organism=gene_result.organism,
                transcript_accession=gene_result.transcript.accession,
                mode=mode.value,
                validated_pairs=validated,
                primer_pairs=primer_pairs_export,
                snps_masked=snps_masked,
                warnings=warnings,
            )

            yield emit("complete", json.loads(result.model_dump_json()))

        except Exception as e:
            logger.exception("stream_pipeline_error", error=str(e))
            yield emit("error", {"stage": "unknown", "message": f"Unexpected error: {e}"})

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
            "Connection": "keep-alive",
        },
    )


def run():
    uvicorn.run("primerforge.api:app", host=settings.api_host, port=settings.api_port, reload=True)


if __name__ == "__main__":
    run()
