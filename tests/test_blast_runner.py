"""Tests for BLAST output parsing and honest specificity fallback.

The parser test is the regression guard for the outfmt column bug: with qseqid
missing from BLAST_OUTFMT, row[0] was a subject accession, no hit ever matched a
query name, and every pair was falsely reported "100% specific".
"""

import pytest

from primerforge.core import specificity
from primerforge.exceptions import BlastError
from primerforge.models.primer import Oligo, OligoType, PrimerPair
from primerforge.utils.blast_runner import BLAST_OUTFMT_FIELDS, _parse_blast_output


def _pair() -> PrimerPair:
    fwd = Oligo(sequence="ACGTACGTACGTACGTACGT", oligo_type=OligoType.FORWARD,
                start=0, length=20, tm=60.0, gc_percent=50.0)
    rev = Oligo(sequence="TGCATGCATGCATGCATGCA", oligo_type=OligoType.REVERSE,
                start=200, length=20, tm=60.0, gc_percent=50.0)
    return PrimerPair(forward=fwd, reverse=rev, product_size=200)


def test_outfmt_starts_with_qseqid():
    # row[0] must be the query name for the parser to map hits.
    assert BLAST_OUTFMT_FIELDS[0] == "qseqid"


def test_parse_blast_output_maps_query_names():
    # 14 tab-separated columns in BLAST_OUTFMT_FIELDS order.
    row = "\t".join([
        "forward", "NC_000001.11", "Homo sapiens chromosome 1",
        "100.0", "20", "0", "0", "1", "20", "1000", "1019", "1e-05", "40.0", "plus",
    ])
    result = _parse_blast_output(row + "\n", {"forward": "ACGT", "reverse": "TGCA"})

    assert len(result["forward"]) == 1
    assert result["reverse"] == []
    hit = result["forward"][0]
    assert hit.subject_id == "NC_000001.11"
    assert hit.percent_identity == 100.0
    assert hit.alignment_length == 20
    assert hit.subject_strand == "plus"


def test_parse_blast_output_empty():
    assert _parse_blast_output("", {"forward": "A", "reverse": "T"}) == {
        "forward": [], "reverse": []
    }


@pytest.mark.asyncio
async def test_specificity_not_checked_when_no_db(monkeypatch):
    """No BLAST DB → honest 'not checked', never a fake specific pass."""
    def _no_db(organism):
        raise BlastError("no database")

    monkeypatch.setattr(specificity, "find_blast_db", _no_db)
    result = await specificity.check_specificity(_pair(), "Homo sapiens")

    assert result.checked is False
    assert result.is_specific is False
    assert result.specificity_score == 0.0
