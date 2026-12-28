#!/usr/bin/env bash
# Fetch a pinned Kraken2 Standard-8 database archive for local contamination screening.
# Research use only — not a validated clinical diagnostic tool.
#
# Usage:
#   bash scripts/fetch_kraken2_db.sh [TARGET_DIR]
#
# Reference index: https://benlangmead.github.io/aws-indexes/k2
# Default archive: k2_standard_08_GB_20250402.tar.gz (~7.5 GB compressed)

set -euo pipefail

TARGET_DIR="${1:-data_cache/kraken2_standard_08gb}"
DB_TAG="k2_standard_08_GB_20250402"
BASE_URL="https://genome-idx.s3.amazonaws.com/kraken"
ARCHIVE="${DB_TAG}.tar.gz"
MD5_FILE="${DB_TAG}.md5"

mkdir -p "${TARGET_DIR}"

echo "Downloading pinned Kraken2 database: ${DB_TAG}"
echo "Destination: ${TARGET_DIR}"
echo "Note: archive is ~7.5 GB and requires ~8 GB disk space after extraction."

wget -c "${BASE_URL}/${ARCHIVE}" -O "${TARGET_DIR}/${ARCHIVE}"
if wget -q "${BASE_URL}/${MD5_FILE}" -O "${TARGET_DIR}/${MD5_FILE}"; then
    (cd "${TARGET_DIR}" && md5sum -c "${MD5_FILE}")
else
    echo "WARNING: Upstream MD5 file not found; recording local SHA-256 instead." >&2
    sha256sum "${TARGET_DIR}/${ARCHIVE}" > "${TARGET_DIR}/${ARCHIVE}.sha256"
fi

tar -xzf "${TARGET_DIR}/${ARCHIVE}" -C "${TARGET_DIR}"
rm -f "${TARGET_DIR}/${ARCHIVE}"

for required in hash.k2d opts.k2d taxo.k2d; do
    if [ ! -f "${TARGET_DIR}/${required}" ]; then
        echo "ERROR: Expected Kraken2 index file missing: ${TARGET_DIR}/${required}" >&2
        exit 1
    fi
done

echo "Kraken2 database ready at: ${TARGET_DIR}"
echo "Run pipeline with: nextflow run main.nf -profile docker --kraken2_db ${TARGET_DIR}"
