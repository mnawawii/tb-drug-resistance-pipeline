process EXTRACT_H37RV_QC_REF {
    label 'process_low'
    container 'quay.io/biocontainers/tb-profiler:7.0.1--pyhdfd78af_0@sha256:ea8f659aa9bc30c161445ef70f6afef2a7e75c4fc678ef793dd46195dec2c38f'

    output:
    path "h37rv_targets.fa",   emit: targets_fasta
    path "reference_info.json", emit: reference_info
    path "versions.yml",        emit: versions

    script:
    """
    set -euo pipefail

    DB_DIR="/usr/local/share/tbprofiler/${params.tbprofiler_db}"
    if [ ! -f "\${DB_DIR}/genome.fasta" ]; then
        echo "ERROR: Missing TB-Profiler reference FASTA at \${DB_DIR}/genome.fasta" >&2
        exit 1
    fi

    python3 - <<'PYEOF'
import hashlib
import json
from pathlib import Path

db_dir = Path("/usr/local/share/tbprofiler/${params.tbprofiler_db}")
fasta_path = db_dir / "genome.fasta"
bed_path = db_dir / "genes.bed"
vars_path = db_dir / "variables.json"

# Compute reference SHA-256 and genome length
h = hashlib.sha256()
with fasta_path.open("rb") as fh:
    for block in iter(lambda: fh.read(65536), b""):
        h.update(block)
ref_sha256 = h.hexdigest()

seq_parts = []
with fasta_path.open("r", encoding="utf-8") as fh:
    for line in fh:
        if not line.startswith(">"):
            seq_parts.append(line.strip())
seq = "".join(seq_parts)

# Extract merged target intervals (+500 bp flanks) for lightweight Kraken2 CI test DB
intervals = []
with bed_path.open("r", encoding="utf-8") as fh:
    for line in fh:
        if not line.strip() or line.startswith("#"):
            continue
        parts = line.strip().split("\\t")
        s = max(0, int(parts[1]) - 500)
        e = min(len(seq), int(parts[2]) + 500)
        intervals.append((s, e))

intervals.sort()
merged = []
for s, e in intervals:
    if merged and s <= merged[-1][1]:
        merged[-1] = (merged[-1][0], max(merged[-1][1], e))
    else:
        merged.append((s, e))

with open("h37rv_targets.fa", "w", encoding="utf-8") as out:
    for idx, (s, e) in enumerate(merged, start=1):
        subseq = seq[s:e]
        out.write(f">h37rv_target_{idx}|kraken:taxid|1773\\n")
        for i in range(0, len(subseq), 80):
            out.write(subseq[i : i + 80] + "\\n")

db_vars = json.loads(vars_path.read_text(encoding="utf-8")) if vars_path.is_file() else {}
ref_info = {
    "reference": {
        "name": "Mycobacterium tuberculosis H37Rv",
        "accession": "NC_000962.3",
        "length_bp": len(seq),
        "sha256": ref_sha256,
    },
    "catalogue": {
        "name": "WHO MTB Mutation Catalogue",
        "version": "${params.tbprofiler_db}",
        "commit": str(db_vars.get("commit") or "${params.tbprofiler_db_commit}"),
        "release_date": db_vars.get("Date") or db_vars.get("date") or "2026-03-11",
    },
}
Path("reference_info.json").write_text(json.dumps(ref_info, indent=2) + "\\n", encoding="utf-8")
PYEOF

    SAMTOOLS_VER=\$(samtools --version | awk 'NR==1 {print \$2}')
    cat <<-END_VERSIONS > versions.yml
    "${task.process}":
        samtools: \${SAMTOOLS_VER}
    END_VERSIONS
    """
}

process H37RV_QC_ALIGN {
    tag "${sample_id}"
    label 'process_medium'
    container 'quay.io/biocontainers/tb-profiler:7.0.1--pyhdfd78af_0@sha256:ea8f659aa9bc30c161445ef70f6afef2a7e75c4fc678ef793dd46195dec2c38f'

    publishDir "${params.outdir}/qc/alignment", mode: 'copy', pattern: "*.{qc_metrics.json,flagstat.txt}"

    input:
    tuple val(sample_id), path(reads)

    output:
    tuple val(sample_id), path("${sample_id}.qc_metrics.json"), emit: metrics_json
    path "${sample_id}.flagstat.txt",                           emit: flagstat
    path "versions.yml",                                        emit: versions

    script:
    """
    set -euo pipefail

    DB_DIR="/usr/local/share/tbprofiler/${params.tbprofiler_db}"
    REF="\${DB_DIR}/genome.fasta"
    BED="\${DB_DIR}/genes.bed"

    bwa mem \\
        -t ${task.cpus} \\
        -R "@RG\\tID:${sample_id}\\tSM:${sample_id}\\tPL:ILLUMINA\\tLB:${sample_id}" \\
        "\${REF}" \\
        ${reads[0]} ${reads[1]} \\
        | samtools sort -@ ${task.cpus} -o ${sample_id}.qc.bam -

    samtools index -@ ${task.cpus} ${sample_id}.qc.bam
    samtools flagstat -@ ${task.cpus} ${sample_id}.qc.bam > ${sample_id}.flagstat.txt

    # Compute exact whole-genome and target-panel depth and >=10x breadth metrics
    samtools depth -a ${sample_id}.qc.bam > genome.depth.tsv
    samtools depth -a -b "\${BED}" ${sample_id}.qc.bam > target.depth.tsv

    python3 - <<'PYEOF'
import json
import re
from pathlib import Path

flagstat_txt = Path("${sample_id}.flagstat.txt").read_text(encoding="utf-8")
total_primary = 0
mapped_primary = 0
for line in flagstat_txt.splitlines():
    if "primary" in line and "mapped" not in line and "duplicates" not in line:
        m = re.match(r"^(\\d+)\\s+\\+", line)
        if m:
            total_primary = int(m.group(1))
    elif "primary mapped" in line:
        m = re.match(r"^(\\d+)\\s+\\+", line)
        if m:
            mapped_primary = int(m.group(1))

if total_primary == 0:
    # Fallback to total/mapped lines
    for line in flagstat_txt.splitlines():
        if "in total" in line:
            total_primary = int(line.split()[0])
        elif " mapped (" in line:
            mapped_primary = int(line.split()[0])

pct_mapped = round((100.0 * mapped_primary / total_primary), 2) if total_primary > 0 else 0.0

def summarize_depth(depth_file: Path) -> tuple[int, float, float, float]:
    counts: dict[int, int] = {}
    total = 0
    total_depth = 0
    cov10 = 0
    with depth_file.open("r", encoding="utf-8") as fh:
        for line in fh:
            parts = line.split("\\t")
            if len(parts) < 3:
                continue
            d = int(parts[2])
            total += 1
            total_depth += d
            if d >= 10:
                cov10 += 1
            counts[d] = counts.get(d, 0) + 1
    if total == 0:
        return 0, 0.0, 0.0, 0.0
    mean_d = round(total_depth / total, 2)
    pct10 = round(100.0 * cov10 / total, 2)
    # Exact median from depth histogram
    mid1 = (total - 1) // 2
    mid2 = total // 2
    cum = 0
    v1 = v2 = None
    for d in sorted(counts):
        cum += counts[d]
        if v1 is None and cum > mid1:
            v1 = d
        if v2 is None and cum > mid2:
            v2 = d
            break
    median_d = round((v1 + v2) / 2.0, 2) if (v1 is not None and v2 is not None) else 0.0
    return total, mean_d, median_d, pct10

g_len, g_mean, g_med, g_cov10 = summarize_depth(Path("genome.depth.tsv"))
t_len, t_mean, t_med, t_cov10 = summarize_depth(Path("target.depth.tsv"))

payload = {
    "sample_id": "${sample_id}",
    "num_reads_total": total_primary,
    "num_reads_mapped": mapped_primary,
    "pct_reads_mapped": pct_mapped,
    "genome_len": g_len,
    "genome_mean_depth": g_mean,
    "genome_median_depth": g_med,
    "genome_cov_10x_pct": g_cov10,
    "target_len": t_len,
    "target_mean_depth": t_mean,
    "target_median_depth": t_med,
    "target_cov_10x_pct": t_cov10,
}
Path("${sample_id}.qc_metrics.json").write_text(json.dumps(payload, indent=2) + "\\n", encoding="utf-8")
PYEOF

    rm -f ${sample_id}.qc.bam ${sample_id}.qc.bam.bai genome.depth.tsv target.depth.tsv

    BWA_VER=\$(bwa 2>&1 | awk '/^Version:/ {print \$2; exit}' || true)
    SAMTOOLS_VER=\$(samtools --version | awk 'NR==1 {print \$2}')
    cat <<-END_VERSIONS > versions.yml
    "${task.process}":
        bwa: \${BWA_VER:-unknown}
        samtools: \${SAMTOOLS_VER}
    END_VERSIONS
    """
}
