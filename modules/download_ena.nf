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

process GENERATE_PHYLO_COHORT_READS {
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

sid = "${sample_id}"
db_dir = Path("/usr/local/share/tbprofiler/${params.tbprofiler_db}")
fasta_path = db_dir / "genome.fasta"
genes_bed = db_dir / "genes.bed"
barcode_bed = db_dir / "barcode.bed"

chunks = []
with fasta_path.open() as fh:
    for line in fh:
        if not line.startswith(">"):
            chunks.append(line.strip().upper())
wt_seq = "".join(chunks)
genome = list(wt_seq)

# Collect up to 4 Coll barcode SNPs per target clade for genuine TB-Profiler lineage typing
target_clades = ("lineage2", "lineage2.2", "lineage2.2.1", "lineage4", "lineage4.3", "lineage4.3.3", "lineage4.9")
clade_snps = {c: [] for c in target_clades}
with barcode_bed.open() as fh:
    for line in fh:
        if not line.strip() or line.startswith("#"):
            continue
        parts = line.strip().split("\\t")
        if len(parts) >= 5 and parts[3] in clade_snps and len(clade_snps[parts[3]]) < 4:
            clade_snps[parts[3]].append((int(parts[2]), parts[4].upper()))

flip = {"A": "G", "G": "A", "C": "T", "T": "C"}
def plant_snp(pos_1based, alt=None):
    cur = genome[pos_1based - 1]
    genome[pos_1based - 1] = alt if alt else flip.get(cur, "A")

# Shared & private planted SNPs inside unmasked H37Rv window 2,751,998..2,782,366
clusta_backbone = [2765000 + i * 200 for i in range(20)]
clusta2_private = [2776000, 2776200, 2776400]               # 3 unmasked SNPs -> <=5 tight cluster
clusta2_pep_masked = [367500, 367700, 367900, 368100, 368300]  # 5 SNPs inside mask.bed (366149..372764) -> MUST be masked
clusta3_private = [2777000 + i * 200 for i in range(9)]     # 9 unmasked SNPs -> <=12 cluster, singleton at <=5
outgrp_backbone = [2753000 + i * 200 for i in range(15)]
outgrp1_private = [2756500 + i * 200 for i in range(12)]
outgrp2_private = [2759500 + i * 200 for i in range(18)]

if sid.startswith("SYNTH-CLUSTA"):
    for cl in ("lineage2", "lineage2.2", "lineage2.2.1"):
        for pos, alt in clade_snps[cl]:
            plant_snp(pos, alt)
    # Revert H37Rv-specific lineage4.9 derived barcode sites so isolate types cleanly as pure lineage2.2.1
    for pos, _alt in clade_snps["lineage4.9"]:
        plant_snp(pos)
    # Plant MDR-TB mutations: rpoB p.Ser450Leu (761155 C>T) & katG p.Ser315Thr (2155168 C>G)
    plant_snp(761155, "T")
    plant_snp(2155168, "G")
    for p in clusta_backbone:
        plant_snp(p)
    if sid == "SYNTH-CLUSTA-02":
        for p in clusta2_private + clusta2_pep_masked:
            plant_snp(p)
    elif sid == "SYNTH-CLUSTA-03":
        for p in clusta3_private:
            plant_snp(p)
elif sid.startswith("SYNTH-OUTGRP"):
    for cl in ("lineage4", "lineage4.3", "lineage4.3.3"):
        for pos, alt in clade_snps[cl]:
            plant_snp(pos, alt)
    for pos, _alt in clade_snps["lineage4.9"]:
        plant_snp(pos)
    for p in outgrp_backbone:
        plant_snp(p)
    if sid == "SYNTH-OUTGRP-01":
        for p in outgrp1_private:
            plant_snp(p)
    elif sid == "SYNTH-OUTGRP-02":
        for p in outgrp2_private:
            plant_snp(p)
        # Convergent rpoB p.Ser450Leu (761155 C>T) -> tests DR-gene homoplasy masking
        plant_snp(761155, "T")
elif sid == "SYNTH-H37RV-WT":
    pass
else:
    raise ValueError(f"Unsupported synthetic phylo sample_id: {sid}")

mut_seq = "".join(genome)

# Build target intervals: genes.bed + 30 kb unmasked core window + 6.6 kb PE/PPE mask window + selected barcode windows
intervals = [
    (2751998, 2782366),
    (366149, 372764),
]
with genes_bed.open() as fh:
    for line in fh:
        if not line.strip() or line.startswith("#"):
            continue
        parts = line.strip().split("\\t")
        intervals.append((max(0, int(parts[1]) - 400), min(len(mut_seq), int(parts[2]) + 400)))
for cl_list in clade_snps.values():
    for pos, _alt in cl_list:
        intervals.append((max(0, pos - 400), min(len(mut_seq), pos + 400)))

intervals.sort()
merged = []
for s, e in intervals:
    if merged and s <= merged[-1][1]:
        merged[-1] = (merged[-1][0], max(merged[-1][1], e))
    else:
        merged.append((s, e))

comp = str.maketrans("ACGTNacgtn", "TGCANtgcan")
def rc(seq):
    return seq.translate(comp)[::-1]

rng = random.Random(202606 + sum(ord(c) for c in sid))
read_len = 150
qual = "I" * read_len

pair_id = 0
with (
    gzip.GzipFile(filename=f"{sid}_R1.fastq.gz", mode="wb", mtime=0) as gz1,
    gzip.GzipFile(filename=f"{sid}_R2.fastq.gz", mode="wb", mtime=0) as gz2,
):
    for s, e in merged:
        region_len = e - s
        if region_len < 360:
            continue
        # Deterministic uniform tiling (~30x) with varying fragment lengths so every pair is unique
        step = 10
        idx = 0
        for pos in range(s, e - 350, step):
            idx += 1
            pair_id += 1
            frag_len = 300 + ((idx * 13) % 50)
            if pos + frag_len > e:
                frag_len = e - pos
            if frag_len < read_len:
                continue
            frag = mut_seq[pos : pos + frag_len]
            gz1.write(f"@{sid}:{pair_id}/1\\n{frag[:read_len]}\\n+\\n{qual}\\n".encode("ascii"))
            gz2.write(f"@{sid}:{pair_id}/2\\n{rc(frag[-read_len:])}\\n+\\n{qual}\\n".encode("ascii"))
PYEOF
    """
}



