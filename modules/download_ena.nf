process DOWNLOAD_ENA {
    tag "${sample_id}"
    label 'process_download'
    container 'quay.io/biocontainers/tb-profiler:7.0.1--pyhdfd78af_0@sha256:ea8f659aa9bc30c161445ef70f6afef2a7e75c4fc678ef793dd46195dec2c38f'

    input:
    tuple val(sample_id), val(r1_url), val(r2_url), val(r1_md5), val(r2_md5)

    output:
    tuple val(sample_id), path("${sample_id}_R{1,2}.fastq.gz"), emit: reads
    path "${sample_id}.md5.verified.txt",                       emit: checksum_log

    script:
    """
    set -euo pipefail

    fetch_and_verify() {
        local url="\$1"
        local out="\$2"
        local expected_md5="\$3"
        local attempt
        for attempt in 1 2 3 4; do
            rm -f "\$out"
            if wget --tries=3 --waitretry=5 --timeout=90 -q -O "\$out" "\$url"; then
                if echo "\${expected_md5}  \${out}" | md5sum -c - >/dev/null 2>&1; then
                    return 0
                fi
                echo "MD5 mismatch for \$out on attempt \$attempt; retrying..." >&2
            else
                echo "Download failed for \$out on attempt \$attempt; retrying..." >&2
            fi
            sleep 5
        done
        echo "ERROR: Failed to download and verify \$out after 4 attempts" >&2
        return 1
    }

    fetch_and_verify "${r1_url}" "${sample_id}_R1.fastq.gz" "${r1_md5}" &
    PID1=\$!
    fetch_and_verify "${r2_url}" "${sample_id}_R2.fastq.gz" "${r2_md5}" &
    PID2=\$!
    wait \$PID1
    wait \$PID2

    cat <<EOF > ${sample_id}.expected.md5
${r1_md5}  ${sample_id}_R1.fastq.gz
${r2_md5}  ${sample_id}_R2.fastq.gz
EOF
    md5sum -c ${sample_id}.expected.md5 > ${sample_id}.md5.verified.txt
    """
}

process GENERATE_TEST_READS {
    tag "${sample_id}"
    label 'process_low'
    container 'quay.io/biocontainers/tb-profiler:7.0.1--pyhdfd78af_0@sha256:ea8f659aa9bc30c161445ef70f6afef2a7e75c4fc678ef793dd46195dec2c38f'

    input:
    val sample_id

    output:
    tuple val(sample_id), path("${sample_id}_R{1,2}.fastq.gz"), emit: reads
    path "${sample_id}.md5.verified.txt",                       emit: checksum_log

    script:
    """
    set -euo pipefail

    python3 - <<'PYEOF'
import gzip
import hashlib
import random
from pathlib import Path

rng = random.Random(2026)
db_dir = Path("/usr/local/share/tbprofiler/${params.tbprofiler_db}")
fasta_path = db_dir / "genome.fasta"
genes_bed = db_dir / "genes.bed"

# Load H37Rv genome sequence
chunks = []
with fasta_path.open() as fh:
    for line in fh:
        if not line.startswith(">"):
            chunks.append(line.strip().upper())
genome = list("".join(chunks))

# Plant canonical rpoB S450L (H37Rv 1-based pos 761155, C -> T) for CI smoke test
assert genome[761155 - 1] == "C", f"Unexpected base at 761155: {genome[761155 - 1]}"
genome[761155 - 1] = "T"
mut_seq = "".join(genome)

# Collect target intervals from genes.bed (padded by 500 bp)
intervals = []
with genes_bed.open() as fh:
    for line in fh:
        if not line.strip() or line.startswith("#"):
            continue
        parts = line.strip().split("\\t")
        s = max(0, int(parts[1]) - 500)
        e = min(len(mut_seq), int(parts[2]) + 500)
        intervals.append((s, e))

# Merge overlapping intervals
intervals.sort()
merged = []
for s, e in intervals:
    if merged and s <= merged[-1][1]:
        merged[-1] = (merged[-1][0], max(merged[-1][1], e))
    else:
        merged.append((s, e))

comp = str.maketrans("ACGTNacgtn", "TGCANtgcan")
def rc(seq: str) -> str:
    return seq.translate(comp)[::-1]

read_len = 150
insert_len = 350
coverage = 35
qual = "I" * read_len

r1_path = Path("${sample_id}_R1.fastq.gz")
r2_path = Path("${sample_id}_R2.fastq.gz")

pair_id = 0
with (
    gzip.GzipFile(filename=str(r1_path), mode="wb", mtime=0) as gz1,
    gzip.GzipFile(filename=str(r2_path), mode="wb", mtime=0) as gz2,
):
    for s, e in merged:
        region_len = e - s
        if region_len < insert_len:
            continue
        n_pairs = max(20, round((region_len * coverage) / (2 * read_len)))
        for _ in range(n_pairs):
            pair_id += 1
            start = rng.randint(s, e - insert_len)
            frag = mut_seq[start : start + insert_len]
            r1 = frag[:read_len]
            r2 = rc(frag[-read_len:])
            gz1.write(f"@${sample_id}:{pair_id}/1\\n{r1}\\n+\\n{qual}\\n".encode("ascii"))
            gz2.write(f"@${sample_id}:{pair_id}/2\\n{r2}\\n+\\n{qual}\\n".encode("ascii"))

def md5_file(p: Path) -> str:
    h = hashlib.md5()
    with p.open("rb") as fh:
        for block in iter(lambda: fh.read(65536), b""):
            h.update(block)
    return h.hexdigest()

with open("${sample_id}.expected.md5", "w") as out:
    out.write(f"{md5_file(r1_path)}  {r1_path.name}\\n")
    out.write(f"{md5_file(r2_path)}  {r2_path.name}\\n")
PYEOF

    md5sum -c ${sample_id}.expected.md5 > ${sample_id}.md5.verified.txt
    """
}

process GENERATE_CONTAMINATED_TEST_READS {
    tag "${sample_id}"
    label 'process_low'
    container 'quay.io/biocontainers/tb-profiler:7.0.1--pyhdfd78af_0@sha256:ea8f659aa9bc30c161445ef70f6afef2a7e75c4fc678ef793dd46195dec2c38f'

    input:
    val sample_id

    output:
    tuple val(sample_id), path("${sample_id}_R{1,2}.fastq.gz"), emit: reads

    script:
    """
    set -euo pipefail

    python3 - <<'PYEOF'
import gzip
from pathlib import Path
import random

rng = random.Random(2027)
comp = str.maketrans("ACGTNacgtn", "TGCANtgcan")
def rc(s: str) -> str:
    return s.translate(comp)[::-1]

# Build identical 20 kb non-MTB decoy contig (cross-language LCG, seed=9001)
state = 9001
bases = ("A", "C", "G", "T")
decoy_chars = []
for _ in range(20000):
    state = (state * 1103515245 + 12345) & 0x7fffffff
    decoy_chars.append(bases[(state >> 16) & 3])
decoy_seq = "".join(decoy_chars)

# Load small slice of H37Rv target sequence so sample has 40% MTB + 60% non-MTB contaminant
fasta = Path("/usr/local/share/tbprofiler/${params.tbprofiler_db}/genome.fasta")
seq_parts = []
with fasta.open() as fh:
    for line in fh:
        if not line.startswith(">"):
            seq_parts.append(line.strip())
h37rv_slice = "".join(seq_parts)[759000:764000]

read_len = 150
insert_len = 350
qual = "I" * read_len

with (
    gzip.GzipFile(filename="${sample_id}_R1.fastq.gz", mode="wb", mtime=0) as gz1,
    gzip.GzipFile(filename="${sample_id}_R2.fastq.gz", mode="wb", mtime=0) as gz2,
):
    pair_id = 0
    for _ in range(400):
        pair_id += 1
        start = rng.randint(0, len(h37rv_slice) - insert_len)
        frag = h37rv_slice[start : start + insert_len]
        gz1.write(f"@${sample_id}:{pair_id}/1\\n{frag[:read_len]}\\n+\\n{qual}\\n".encode("ascii"))
        gz2.write(f"@${sample_id}:{pair_id}/2\\n{rc(frag[-read_len:])}\\n+\\n{qual}\\n".encode("ascii"))
    for _ in range(600):
        pair_id += 1
        start = rng.randint(0, len(decoy_seq) - insert_len)
        frag = decoy_seq[start : start + insert_len]
        gz1.write(f"@${sample_id}:{pair_id}/1\\n{frag[:read_len]}\\n+\\n{qual}\\n".encode("ascii"))
        gz2.write(f"@${sample_id}:{pair_id}/2\\n{rc(frag[-read_len:])}\\n+\\n{qual}\\n".encode("ascii"))
PYEOF
    """
}

process GENERATE_HETERORESISTANCE_TEST_READS {
    tag "${sample_id}"
    label 'process_low'
    container 'quay.io/biocontainers/tb-profiler:7.0.1--pyhdfd78af_0@sha256:ea8f659aa9bc30c161445ef70f6afef2a7e75c4fc678ef793dd46195dec2c38f'

    input:
    val sample_id

    output:
    tuple val(sample_id), path("${sample_id}_R{1,2}.fastq.gz"), emit: reads

    script:
    """
    set -euo pipefail

    python3 - <<'PYEOF'
import gzip
from pathlib import Path
import random

rng = random.Random(2028)
db_dir = Path("/usr/local/share/tbprofiler/${params.tbprofiler_db}")
fasta_path = db_dir / "genome.fasta"
genes_bed = db_dir / "genes.bed"

chunks = []
with fasta_path.open() as fh:
    for line in fh:
        if not line.startswith(">"):
            chunks.append(line.strip().upper())
wt_seq = "".join(chunks)

# Plant sub-threshold embB p.Gln497Arg (H37Rv 1-based pos 4248003, A -> G) at 5% minor AF
mut_list = list(wt_seq)
assert mut_list[4248003 - 1] == "A", f"Unexpected base at 4248003: {mut_list[4248003 - 1]}"
mut_list[4248003 - 1] = "G"
mut_seq = "".join(mut_list)

intervals = []
with genes_bed.open() as fh:
    for line in fh:
        if not line.strip() or line.startswith("#"):
            continue
        parts = line.strip().split("\\t")
        s = max(0, int(parts[1]) - 500)
        e = min(len(wt_seq), int(parts[2]) + 500)
        intervals.append((s, e))

intervals.sort()
merged = []
for s, e in intervals:
    if merged and s <= merged[-1][1]:
        merged[-1] = (merged[-1][0], max(merged[-1][1], e))
    else:
        merged.append((s, e))

comp = str.maketrans("ACGTNacgtn", "TGCANtgcan")
def rc(seq: str) -> str:
    return seq.translate(comp)[::-1]

read_len = 150
insert_len = 350
qual = "I" * read_len
pos0 = 4248003 - 1

r1_path = Path("${sample_id}_R1.fastq.gz")
r2_path = Path("${sample_id}_R2.fastq.gz")

pair_id = 0
with (
    gzip.GzipFile(filename=str(r1_path), mode="wb", mtime=0) as gz1,
    gzip.GzipFile(filename=str(r2_path), mode="wb", mtime=0) as gz2,
):
    # Background 35x WT reads across all resistance genes (skip direct overlap of pos0 so we control exact AF at pos0)
    for s, e in merged:
        region_len = e - s
        if region_len < insert_len:
            continue
        n_pairs = max(20, round((region_len * 35) / (2 * read_len)))
        for _ in range(n_pairs):
            start = rng.randint(s, e - insert_len)
            # Exclude fragments whose R1 or R2 covers pos0; we add deterministic 120x spike-in over pos0 below
            if (start <= pos0 < start + read_len) or (start + insert_len - read_len <= pos0 < start + insert_len):
                continue
            pair_id += 1
            frag = wt_seq[start : start + insert_len]
            gz1.write(f"@${sample_id}:{pair_id}/1\\n{frag[:read_len]}\\n+\\n{qual}\\n".encode("ascii"))
            gz2.write(f"@${sample_id}:{pair_id}/2\\n{rc(frag[-read_len:])}\\n+\\n{qual}\\n".encode("ascii"))

    # Exact deterministic 120x coverage over embB pos 4248003: 114 WT + 6 MUT (= 5.0% AF, 3 forward + 3 reverse)
    for idx in range(120):
        is_mut = idx < 6
        src = mut_seq if is_mut else wt_seq
        pair_id += 1
        frag_len = 280 + (idx // 80) * 23 + (idx % 23) * 3
        offset = 25 + ((idx * 11) % 95)
        if idx % 2 == 0:
            # R1 (forward strand) covers pos0
            start = pos0 - offset
        else:
            # R2 (reverse strand) covers pos0
            start = pos0 - (frag_len - read_len) - offset
        frag = src[start : start + frag_len]
        gz1.write(f"@${sample_id}:{pair_id}/1\\n{frag[:read_len]}\\n+\\n{qual}\\n".encode("ascii"))
        gz2.write(f"@${sample_id}:{pair_id}/2\\n{rc(frag[-read_len:])}\\n+\\n{qual}\\n".encode("ascii"))
PYEOF
    """
}


