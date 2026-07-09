"""PrimerForge MCP server -- exposes primer design tools to AI agents."""

import asyncio
import json

from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.types import TextContent, Tool

from primerforge.core.gene_resolver import resolve_gene
from primerforge.core.pipeline import design_and_validate
from primerforge.core.primer_designer import design_primers
from primerforge.core.snp_fetcher import fetch_and_mask
from primerforge.core.specificity import check_specificity
from primerforge.core.thermodynamics import analyze_thermodynamics
from primerforge.core.validator import validate_and_rank
from primerforge.exceptions import PrimerForgeError
from primerforge.models.primer import DesignMode, DesignRequest, Oligo, OligoType, PrimerPair

app = Server("primerforge")


def _json_response(data) -> list[TextContent]:
    if hasattr(data, "model_dump"):
        text = json.dumps(data.model_dump(), indent=2, default=str)
    elif isinstance(data, list):
        text = json.dumps([d.model_dump() if hasattr(d, "model_dump") else d for d in data], indent=2, default=str)
    else:
        text = json.dumps(data, indent=2, default=str)
    return [TextContent(type="text", text=text)]


def _calc_gc(seq: str) -> float:
    seq = seq.upper()
    gc = sum(1 for c in seq if c in "GC")
    return round(gc / len(seq) * 100, 1) if seq else 0.0


def _make_pair(fwd_seq: str, rev_seq: str, product_size: int, probe_seq: str | None = None) -> PrimerPair:
    forward = Oligo(sequence=fwd_seq.upper(), oligo_type=OligoType.FORWARD, start=0, length=len(fwd_seq), tm=0.0, gc_percent=_calc_gc(fwd_seq))
    reverse = Oligo(sequence=rev_seq.upper(), oligo_type=OligoType.REVERSE, start=product_size, length=len(rev_seq), tm=0.0, gc_percent=_calc_gc(rev_seq))
    probe = None
    if probe_seq:
        probe = Oligo(sequence=probe_seq.upper(), oligo_type=OligoType.PROBE, start=len(fwd_seq), length=len(probe_seq), tm=0.0, gc_percent=_calc_gc(probe_seq))
    return PrimerPair(forward=forward, reverse=reverse, probe=probe, product_size=product_size)


@app.list_tools()
async def list_tools() -> list[Tool]:
    return [
        Tool(name="resolve_gene", description="Resolve a gene symbol/ID/accession to mRNA sequence + exon map + metadata. Examples: 'BRCA1', '672', 'NM_007294.4'", inputSchema={"type": "object", "properties": {"gene": {"type": "string", "description": "Gene symbol, NCBI Gene ID, or RefSeq accession"}, "organism": {"type": "string", "description": "Organism name", "default": "Homo sapiens"}, "transcript_variant": {"type": "string", "description": "Specific transcript accession"}}, "required": ["gene"]}),
        Tool(name="fetch_snps", description="Fetch common SNPs for a transcript and return masked sequence (polymorphic positions -> N).", inputSchema={"type": "object", "properties": {"sequence": {"type": "string"}, "accession": {"type": "string"}, "maf_threshold": {"type": "number", "default": 0.01}}, "required": ["sequence", "accession"]}),
        Tool(name="design_primers", description="Design PCR primers via Primer3. Modes: standard, qpcr (with TaqMan probe), rt_pcr (exon-junction spanning), snp_aware.", inputSchema={"type": "object", "properties": {"sequence": {"type": "string"}, "mode": {"type": "string", "enum": ["standard", "qpcr", "rt_pcr", "snp_aware"], "default": "standard"}, "product_size_min": {"type": "integer", "default": 100}, "product_size_max": {"type": "integer", "default": 300}, "num_return": {"type": "integer", "default": 5}, "masked_sequence": {"type": "string"}, "exon_junctions": {"type": "array", "items": {"type": "integer"}}}, "required": ["sequence"]}),
        Tool(name="check_specificity", description="Check primer pair specificity via local BLAST+. Finds off-target amplicons.", inputSchema={"type": "object", "properties": {"forward_sequence": {"type": "string"}, "reverse_sequence": {"type": "string"}, "organism": {"type": "string", "default": "Homo sapiens"}, "expected_product_size": {"type": "integer", "default": 200}}, "required": ["forward_sequence", "reverse_sequence"]}),
        Tool(name="analyze_thermo", description="Thermodynamic analysis: Tm, self-dimers, cross-dimers, hairpins, 3' stability.", inputSchema={"type": "object", "properties": {"forward_sequence": {"type": "string"}, "reverse_sequence": {"type": "string"}, "probe_sequence": {"type": "string"}}, "required": ["forward_sequence", "reverse_sequence"]}),
        Tool(name="validate_and_rank", description="Score (0-100) and rank primer pairs on specificity, Tm, GC%, dimers, hairpins.", inputSchema={"type": "object", "properties": {"primer_pairs": {"type": "array", "items": {"type": "object", "properties": {"forward_sequence": {"type": "string"}, "reverse_sequence": {"type": "string"}, "product_size": {"type": "integer"}}}}, "mode": {"type": "string", "enum": ["standard", "qpcr", "rt_pcr", "snp_aware"], "default": "standard"}}, "required": ["primer_pairs"]}),
        Tool(name="design_and_validate", description="Full pipeline: gene name -> validated, ranked primer pairs in one call. Recommended for most use cases.", inputSchema={"type": "object", "properties": {"gene": {"type": "string", "description": "Gene symbol, ID, or accession"}, "organism": {"type": "string", "default": "Homo sapiens"}, "mode": {"type": "string", "enum": ["standard", "qpcr", "rt_pcr", "snp_aware"], "default": "standard"}, "product_size_min": {"type": "integer", "default": 100}, "product_size_max": {"type": "integer", "default": 300}, "num_return": {"type": "integer", "default": 5}, "skip_specificity": {"type": "boolean", "default": False}, "transcript_variant": {"type": "string"}}, "required": ["gene"]}),
    ]


@app.call_tool()
async def call_tool(name: str, arguments: dict) -> list[TextContent]:
    try:
        if name == "resolve_gene":
            result = await resolve_gene(arguments["gene"], arguments.get("organism", "Homo sapiens"), arguments.get("transcript_variant"))
            return _json_response(result)
        elif name == "fetch_snps":
            result = await fetch_and_mask(arguments["sequence"], arguments["accession"], maf_threshold=arguments.get("maf_threshold", 0.01))
            return _json_response(result)
        elif name == "design_primers":
            mode = DesignMode(arguments.get("mode", "standard"))
            req = DesignRequest(sequence=arguments["sequence"], mode=mode, product_size_range=(arguments.get("product_size_min", 100), arguments.get("product_size_max", 300)), num_return=arguments.get("num_return", 5), masked_sequence=arguments.get("masked_sequence"), exon_junctions=arguments.get("exon_junctions", []))
            return _json_response(design_primers(req))
        elif name == "check_specificity":
            pair = _make_pair(arguments["forward_sequence"], arguments["reverse_sequence"], arguments.get("expected_product_size", 200))
            return _json_response(await check_specificity(pair, arguments.get("organism", "Homo sapiens")))
        elif name == "analyze_thermo":
            pair = _make_pair(arguments["forward_sequence"], arguments["reverse_sequence"], 200, arguments.get("probe_sequence"))
            return _json_response(analyze_thermodynamics(pair))
        elif name == "validate_and_rank":
            pairs = [_make_pair(p["forward_sequence"], p["reverse_sequence"], p.get("product_size", 200)) for p in arguments["primer_pairs"]]
            thermos = [analyze_thermodynamics(p) for p in pairs]
            mode = DesignMode(arguments.get("mode", "standard"))
            return _json_response(validate_and_rank(pairs, thermos, [None] * len(pairs), mode))
        elif name == "design_and_validate":
            mode = DesignMode(arguments.get("mode", "standard"))
            psr = (arguments.get("product_size_min", 100), arguments.get("product_size_max", 300)) if "product_size_min" in arguments else None
            result = await design_and_validate(gene=arguments["gene"], organism=arguments.get("organism"), mode=mode, product_size_range=psr, num_return=arguments.get("num_return", 5), skip_specificity=arguments.get("skip_specificity", False), transcript_variant=arguments.get("transcript_variant"))
            return _json_response(result)
        else:
            return [TextContent(type="text", text=f"Unknown tool: {name}")]
    except PrimerForgeError as e:
        return [TextContent(type="text", text=f"PrimerForge error: {e}")]
    except Exception as e:
        return [TextContent(type="text", text=f"Unexpected error: {type(e).__name__}: {e}")]


def main():
    from primerforge.utils.logging import configure_logging

    configure_logging()  # JSON logs to stderr — keeps stdout clean for MCP JSON-RPC
    asyncio.run(_run())

async def _run():
    async with stdio_server() as (read_stream, write_stream):
        await app.run(read_stream, write_stream, app.create_initialization_options())

if __name__ == "__main__":
    main()
