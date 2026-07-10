#!/usr/bin/env bash
#
# Provision the human-genome BLAST+ database for PrimerForge specificity checking.
#
# Builds a single-volume BLAST+ v5 nucleotide DB named GRCh38_latest_genomic from
# the NCBI RefSeq human genome FASTA and uploads it to the GCS bucket that the
# Cloud Run service mounts at /mnt/blast_dbs. Once present, off-target specificity
# runs for real (today prod honestly reports "not checked" because the bucket is empty).
#
# WHERE TO RUN THIS (needs ~15 GB free disk, a few CPUs, ~20-40 min):
#   • A GCE VM in bio-agent-prod (recommended — fast network to GCS), or
#   • Google Cloud Shell with an ephemeral disk, or
#   • Any machine with BLAST+ and an authenticated gcloud.
# Do NOT run it inside the Cloud Run container.
#
# Prereqs on the runner:
#   • makeblastdb (BLAST+):  apt-get install -y ncbi-blast+   |   conda install -c bioconda blast
#   • gcloud authenticated with write access to the bucket's project
#
# Usage:
#   ./scripts/provision_blast_db.sh
#   BUCKET=gs://my-other-bucket PROJECT=my-proj ./scripts/provision_blast_db.sh
#
set -euo pipefail

# --- config (override via env) ---
BUCKET="${BUCKET:-gs://primerforge-blast-dbs}"
PROJECT="${PROJECT:-bio-agent-prod}"
REGION="${REGION:-europe-west1}"
SERVICE="${SERVICE:-primerforge-api}"
DB_NAME="GRCh38_latest_genomic"   # MUST match core/blast_runner.py org_db_map["homo sapiens"]
FASTA_URL="https://ftp.ncbi.nlm.nih.gov/refseq/H_sapiens/annotation/GRCh38_latest/refseq_identifiers/GRCh38_latest_genomic.fna.gz"

# --- preflight ---
command -v makeblastdb >/dev/null || { echo "ERROR: makeblastdb not found. Install BLAST+ (apt-get install ncbi-blast+ / conda install -c bioconda blast)."; exit 1; }
command -v gcloud      >/dev/null || { echo "ERROR: gcloud not found."; exit 1; }

WORKDIR="$(mktemp -d)"
trap 'rm -rf "$WORKDIR"' EXIT
cd "$WORKDIR"
echo "Working directory: $WORKDIR"

echo "[1/5] Downloading GRCh38 genomic FASTA (~1 GB compressed)…"
curl -fSL --retry 3 --retry-delay 5 -o genome.fna.gz "$FASTA_URL"

echo "[2/5] Decompressing (~3 GB uncompressed)…"
gunzip -f genome.fna.gz   # -> genome.fna

echo "[3/5] Building BLAST+ v5 nucleotide DB '$DB_NAME' (this is the slow step)…"
makeblastdb \
  -in genome.fna \
  -dbtype nucl \
  -blastdb_version 5 \
  -parse_seqids \
  -title "GRCh38 latest genomic (RefSeq)" \
  -out "$DB_NAME"

echo "[4/4] Uploading DB files to $BUCKET/ …"
# Uploads GRCh38_latest_genomic.{ndb,nhr,nin,nog,nos,not,nsq,ntf,nto,…}
gcloud storage cp "${DB_NAME}".* "$BUCKET/" --project "$PROJECT"

echo
echo "✅ Done. Bucket now contains:"
gcloud storage ls "$BUCKET/" --project "$PROJECT"
echo
echo "The DB is baked into the API image at BUILD time (cloudbuild.yaml pulls it from"
echo "this bucket), so to SHIP it you must rebuild + redeploy from the repo root:"
echo "  gcloud builds submit --config cloudbuild.yaml --project $PROJECT ."
echo "  gcloud run services replace cloudrun.yaml --region $REGION --project $PROJECT"
echo
echo "Verify specificity now runs (expect specificity_checked: true and real off_target counts):"
echo "  curl -sN -X POST https://primerforge-api-122380760616.${REGION}.run.app/api/v1/stream/design-and-validate \\"
echo "    -H 'Content-Type: application/json' \\"
echo "    -d '{\"gene\":\"TP53\",\"mode\":\"standard\",\"num_return\":1,\"skip_specificity\":false}' | grep pair_specificity"
