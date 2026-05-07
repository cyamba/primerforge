# PrimerForge — Development Context

## Project Identity
**PrimerForge** is an AI-native PCR primer design platform by YambaCode AB.
It exposes bioinformatics primer design as both an MCP server (for Claude Code / agentic AI)
and a FastAPI HTTP service (for web apps and integrations).

## Architecture Overview
```
Agent/User → MCP tools / HTTP API
                ↓
         design_and_validate (orchestrator)
           ├── resolve_gene      (NCBI Entrez → sequence + exon map)
           ├── fetch_snps        (dbSNP → mask positions)
           ├── design_primers    (Primer3-py engine, 4 modes)
           ├── check_specificity (local BLAST+ off-target scan)
           ├── analyze_thermo    (Tm, dimers, hairpins, ΔG)
           └── validate_and_rank (score 0-100, rank pairs)
```

## Tech Stack
- **Language**: Python 3.11+
- **MCP SDK**: `mcp` (Model Context Protocol Python SDK)
- **HTTP**: FastAPI + uvicorn
- **Primer design**: primer3-py (bindings to Primer3 2.6.1)
- **Sequence data**: Biopython (Bio.Entrez, Bio.SeqIO, Bio.Blast)
- **Specificity**: Local BLAST+ (blastn-short, word_size=7)
- **Validation**: Pydantic v2
- **Async HTTP**: httpx
- **Testing**: pytest + pytest-asyncio

## Key Design Decisions
1. **Dual interface from day one**: Every core function is callable via MCP tool AND HTTP endpoint.
   The core logic lives in `src/primerforge/core/`, both interfaces are thin wrappers.
2. **Mode-based primer design**: `design_primers` takes a `mode` param (standard|qpcr|rt_pcr|snp_aware)
   rather than separate tools per use case. This keeps the tool surface clean for agents.
3. **Local BLAST+**: Specificity checking runs against local databases for speed and reliability.
   Remote NCBI BLAST API is a future fallback option.
4. **SNP masking**: Before primer design, known SNPs (MAF ≥ 0.01 from dbSNP) are hard-masked
   with 'N' to prevent primer binding at polymorphic sites.
5. **Exon-aware design**: For RT-PCR mode, primers are forced to span exon-exon junctions
   to exclude genomic DNA amplification.

## Module Responsibilities
- `core/gene_resolver.py` — NCBI Gene/Nuccore lookup, transcript selection, exon boundary extraction
- `core/snp_fetcher.py` — dbSNP query for common variants in primer binding regions
- `core/primer_designer.py` — Primer3-py wrapper with mode-specific parameter profiles
- `core/specificity.py` — BLAST+ subprocess management, off-target filtering
- `core/thermodynamics.py` — Oligo Tm, ΔG, self/cross-dimer, hairpin analysis
- `core/validator.py` — Multi-criteria scoring (0-100) and ranking
- `models/` — Pydantic v2 schemas for all data flowing through the pipeline
- `utils/ncbi_client.py` — Async NCBI E-utilities client with rate limiting
- `utils/blast_runner.py` — BLAST+ subprocess lifecycle management
- `server.py` — MCP server exposing 7 tools
- `api.py` — FastAPI app mirroring MCP tools as HTTP endpoints

## Coding Conventions
- All public functions have docstrings with Args/Returns sections
- Type hints everywhere (use `|` union syntax, not `Optional`)
- Pydantic models for all inputs/outputs (no raw dicts crossing module boundaries)
- Async by default for I/O-bound operations (NCBI calls, BLAST)
- Sync for CPU-bound (Primer3 design, thermodynamic calculations)
- Errors are domain-specific exceptions inheriting from `PrimerForgeError`
- Logging via `structlog` with context binding

## Testing Strategy
- Unit tests per core module with mocked NCBI/BLAST responses
- Integration tests with real Primer3 (primer3-py is fast, no mock needed)
- Fixture data in `tests/fixtures/` (sample gene records, BLAST results)
- `pytest-asyncio` for async test functions

## Environment Variables
- `NCBI_API_KEY` — NCBI E-utilities API key (optional, increases rate limit to 10/s)
- `NCBI_EMAIL` — Required by NCBI for E-utilities usage
- `BLAST_DB_PATH` — Path to local BLAST+ databases (default: `./data/blast_dbs/`)
- `BLAST_BIN_PATH` — Path to BLAST+ binaries (default: system PATH)
- `PRIMERFORGE_LOG_LEVEL` — Logging level (default: INFO)

## Running
```bash
# MCP server (for Claude Code)
python -m primerforge.server

# HTTP API (for web/integrations)
uvicorn primerforge.api:app --host 0.0.0.0 --port 8000

# Tests
pytest tests/ -v
```

## MCP Configuration (claude_desktop_config.json)
```json
{
  "mcpServers": {
    "primerforge": {
      "command": "python",
      "args": ["-m", "primerforge.server"],
      "cwd": "/path/to/primerforge",
      "env": {
        "NCBI_EMAIL": "your@email.com",
        "NCBI_API_KEY": "your_key"
      }
    }
  }
}
```

## Current Status
- [x] Project structure and models
- [x] Core pipeline modules
- [x] MCP server
- [x] FastAPI HTTP API
- [x] Unit tests
- [ ] Local BLAST+ database setup script
- [ ] Integration tests with live NCBI
- [ ] PDF report export
- [ ] Web UI (future)
