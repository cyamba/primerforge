"""BLAST+ subprocess lifecycle management."""

import asyncio
import csv
import io
import shutil
import tempfile
from pathlib import Path

import structlog

from primerforge.exceptions import BlastError
from primerforge.models.blast import BlastHit
from primerforge.models.config import settings

logger = structlog.get_logger()

# Tabular (outfmt 6) fields in the EXACT order _parse_blast_output reads them.
# qseqid MUST be first so row[0] is the query name ("forward"/"reverse") — omitting
# it (the previous bug) made every hit fail the name match and get dropped, so every
# pair was falsely reported "100% specific".
BLAST_OUTFMT_FIELDS = [
    "qseqid", "sseqid", "stitle", "pident", "length", "mismatch",
    "gapopen", "qstart", "qend", "sstart", "send", "evalue", "bitscore", "sstrand",
]
BLAST_OUTFMT = "6 " + " ".join(BLAST_OUTFMT_FIELDS)


def find_blastn() -> str:
    """Locate the blastn binary.

    Returns:
        Path to blastn executable

    Raises:
        BlastError: If blastn is not found
    """
    if settings.blast_bin_path:
        path = Path(settings.blast_bin_path) / "blastn"
        if path.exists():
            return str(path)

    path = shutil.which("blastn")
    if path:
        return path

    raise BlastError(
        "blastn not found. Install BLAST+ or set PRIMERFORGE_BLAST_BIN_PATH. "
        "Install via: conda install -c bioconda blast  OR  apt install ncbi-blast+"
    )


def find_blast_db(organism: str = "Homo sapiens") -> str:
    """Find the appropriate BLAST database for an organism.

    Args:
        organism: Organism name

    Returns:
        Path to BLAST database

    Raises:
        BlastError: If no suitable database is found
    """
    db_path = Path(settings.blast_db_path)

    # Map common organisms to database names
    org_db_map = {
        "homo sapiens": "GRCh38_latest_genomic",
        "mus musculus": "GRCm39_latest_genomic",
        "rattus norvegicus": "mRatBN7.2_latest_genomic",
        "danio rerio": "GRCz11_latest_genomic",
        "drosophila melanogaster": "dmel_latest_genomic",
        "saccharomyces cerevisiae": "R64_latest_genomic",
    }

    org_lower = organism.lower()
    db_name = org_db_map.get(org_lower, "nt")

    # Check if the database exists
    db_file = db_path / db_name
    for ext in [".ndb", ".nsq", ".nin"]:
        if (db_path / f"{db_name}{ext}").exists():
            return str(db_file)

    # Fallback: check for any .ndb files in the db directory
    if db_path.exists():
        ndb_files = list(db_path.glob("*.ndb"))
        if ndb_files:
            return str(ndb_files[0]).replace(".ndb", "")

    raise BlastError(
        f"No BLAST database found for {organism} at {db_path}. "
        f"Download with: update_blastdb.pl --decompress {db_name} "
        f"or set PRIMERFORGE_BLAST_DB_PATH to your database directory."
    )


async def run_blastn(
    query_sequences: dict[str, str],
    database: str,
    evalue: float | None = None,
    word_size: int | None = None,
    num_threads: int | None = None,
    max_target_seqs: int = 500,
    task: str = "blastn-short",
) -> dict[str, list[BlastHit]]:
    """Run blastn against a local database.

    Args:
        query_sequences: Dict of {name: sequence} pairs
        database: Path to BLAST database
        evalue: E-value threshold
        word_size: Word size for matching
        num_threads: Number of threads
        max_target_seqs: Maximum target sequences per query
        task: BLAST task type (blastn-short for primers)

    Returns:
        Dict of {query_name: [BlastHit, ...]}
    """
    if evalue is None:
        evalue = settings.blast_evalue
    if word_size is None:
        word_size = settings.blast_word_size
    if num_threads is None:
        num_threads = settings.blast_num_threads

    blastn = find_blastn()

    # Write query sequences to temp FASTA
    with tempfile.NamedTemporaryFile(
        mode="w", suffix=".fasta", delete=False
    ) as query_file:
        for name, seq in query_sequences.items():
            query_file.write(f">{name}\n{seq}\n")
        query_path = query_file.name

    try:
        cmd = [
            blastn,
            "-task", task,
            "-query", query_path,
            "-db", database,
            "-evalue", str(evalue),
            "-word_size", str(word_size),
            "-num_threads", str(num_threads),
            "-max_target_seqs", str(max_target_seqs),
            "-outfmt", BLAST_OUTFMT,
            "-dust", "no",
            "-soft_masking", "false",
            "-reward", "1",
            "-penalty", "-3",
            "-gapopen", "5",
            "-gapextend", "2",
        ]

        logger.info("running_blastn", database=database, num_queries=len(query_sequences))

        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=300)

        if proc.returncode != 0:
            err_msg = stderr.decode().strip()
            raise BlastError(f"blastn exited with code {proc.returncode}: {err_msg}")

        return _parse_blast_output(stdout.decode(), query_sequences)

    finally:
        Path(query_path).unlink(missing_ok=True)


def _parse_blast_output(
    output: str, query_sequences: dict[str, str]
) -> dict[str, list[BlastHit]]:
    """Parse tabular BLAST output into BlastHit objects.

    Args:
        output: Raw BLAST tabular output
        query_sequences: Original query sequences (for name mapping)

    Returns:
        Dict of {query_name: [BlastHit, ...]}
    """
    results: dict[str, list[BlastHit]] = {name: [] for name in query_sequences}

    if not output.strip():
        return results

    reader = csv.reader(io.StringIO(output), delimiter="\t")
    for row in reader:
        if len(row) < len(BLAST_OUTFMT_FIELDS):
            continue

        # Query name is the first field in the FASTA header
        query_name = row[0] if row[0] in results else None
        if query_name is None:
            # Try matching by checking if it starts with any known name
            for name in results:
                if row[0].startswith(name):
                    query_name = name
                    break
        if query_name is None:
            continue

        try:
            hit = BlastHit(
                subject_id=row[1] if len(row) > 1 else "",
                subject_title=row[2] if len(row) > 2 else "",
                percent_identity=float(row[3]) if len(row) > 3 else 0.0,
                alignment_length=int(row[4]) if len(row) > 4 else 0,
                mismatches=int(row[5]) if len(row) > 5 else 0,
                gap_opens=int(row[6]) if len(row) > 6 else 0,
                query_start=int(row[7]) if len(row) > 7 else 0,
                query_end=int(row[8]) if len(row) > 8 else 0,
                subject_start=int(row[9]) if len(row) > 9 else 0,
                subject_end=int(row[10]) if len(row) > 10 else 0,
                evalue=float(row[11]) if len(row) > 11 else 0.0,
                bit_score=float(row[12]) if len(row) > 12 else 0.0,
                subject_strand=row[13] if len(row) > 13 else "plus",
            )
            results[query_name].append(hit)
        except (ValueError, IndexError) as e:
            logger.warning("blast_parse_error", row=row, error=str(e))
            continue

    return results
