def isRemoteUri(String pathStr) {
    return pathStr ==~ /^(https?|ftp):\/\/.+$/
}

def resolveLocalFastq(String rawPath, Path baseDir) {
    def candidate = file(rawPath)
    if (candidate.exists()) {
        return candidate
    }
    def relativeCandidate = file("${baseDir}/${rawPath}")
    if (relativeCandidate.exists()) {
        return relativeCandidate
    }
    return null
}

def parseSamplesheetRow(Map row, Set<String> seenIds, boolean allowLegacy) {
    def isLegacy = !row.containsKey('sample_id') && row.containsKey('sample')
    if (isLegacy && !allowLegacy) {
        return [error: "Legacy 3-column samplesheet ('sample,fastq_1,fastq_2') rejected. Use Samplesheet v1 columns (sample_id,fastq_1,fastq_2,platform,assay,batch_id) or pass --allow_legacy_samplesheet true."]
    }

    def sampleId = (isLegacy ? row.sample : row.sample_id)?.toString()?.trim() ?: ''
    if (!sampleId) {
        return [error: "Missing required 'sample_id' in samplesheet row: ${row}"]
    }
    if (!(sampleId ==~ /^[A-Za-z][A-Za-z0-9_-]{2,63}$/)) {
        return [error: "Invalid pseudonymous sample_id '${sampleId}': must match ^[A-Za-z][A-Za-z0-9_-]{2,63}\$ (no spaces, emails, paths, or pure numeric IDs)."]
    }
    if (sampleId =~ /(19|20)[0-9]{2}(0[1-9]|1[0-2])(0[1-9]|[12][0-9]|3[01])/) {
        return [error: "Invalid pseudonymous sample_id '${sampleId}': must not contain YYYYMMDD date-of-birth patterns."]
    }
    if (!seenIds.add(sampleId)) {
        return [error: "Duplicate sample_id '${sampleId}' found in samplesheet."]
    }

    def fastq1 = (row.fastq_1 ?: row.fastq_1_url ?: '').toString().trim()
    def fastq2 = (row.fastq_2 ?: row.fastq_2_url ?: '').toString().trim()
    def fastq1Md5 = (row.fastq_1_md5 ?: '').toString().trim()
    def fastq2Md5 = (row.fastq_2_md5 ?: '').toString().trim()

    def platform = isLegacy ? 'illumina' : (row.platform ?: '').toString().trim().toLowerCase()
    def assay = isLegacy ? 'wgs' : (row.assay ?: '').toString().trim().toLowerCase()
    def batchId = isLegacy ? 'LEGACY-BATCH' : (row.batch_id ?: '').toString().trim()
    def collectionDate = (row.collection_date ?: '').toString().trim()
    def pdstFile = (row.pdst_file ?: '').toString().trim()

    if (!(platform in ['illumina', 'nanopore'])) {
        return [error: "Invalid platform '${platform}' for sample '${sampleId}': expected 'illumina' or 'nanopore'."]
    }
    if (!(assay in ['wgs', 'tngs_amplicon'])) {
        return [error: "Invalid assay '${assay}' for sample '${sampleId}': expected 'wgs' or 'tngs_amplicon'."]
    }
    if (!(batchId ==~ /^[A-Za-z0-9][A-Za-z0-9._-]{1,63}$/)) {
        return [error: "Invalid batch_id '${batchId}' for sample '${sampleId}': expected 2-64 alphanumeric/._- characters."]
    }
    if (!fastq1 || !(fastq1 ==~ /^([^\s]+)\.(fastq|fq)(\.gz)?$/)) {
        return [error: "Invalid fastq_1 '${fastq1}' for sample '${sampleId}': expected a .fastq[.gz] or .fq[.gz] path/URL."]
    }
    if (platform == 'illumina') {
        if (!fastq2 || !(fastq2 ==~ /^([^\s]+)\.(fastq|fq)(\.gz)?$/)) {
            return [error: "Invalid or missing fastq_2 '${fastq2}' for Illumina sample '${sampleId}'."]
        }
        if (fastq1 == fastq2) {
            return [error: "fastq_1 and fastq_2 must not be identical for sample '${sampleId}': ${fastq1}"]
        }
    } else if (platform == 'nanopore' && fastq2) {
        return [error: "Nanopore sample '${sampleId}' expects empty fastq_2, got '${fastq2}'."]
    }

    if (collectionDate && !(collectionDate ==~ /^[0-9]{4}-(0[1-9]|1[0-2])(-(0[1-9]|[12][0-9]|3[01]))?$/)) {
        return [error: "Invalid collection_date '${collectionDate}' for sample '${sampleId}': expected YYYY-MM-DD or YYYY-MM."]
    }
    if (pdstFile && !(pdstFile ==~ /^[^\s]+\.(csv|tsv)$/)) {
        return [error: "Invalid pdst_file '${pdstFile}' for sample '${sampleId}': expected a .csv or .tsv path."]
    }
    if (fastq1Md5 && !(fastq1Md5 ==~ /^[a-f0-9]{32}$/)) {
        return [error: "Invalid fastq_1_md5 '${fastq1Md5}' for sample '${sampleId}': expected 32 lowercase hex characters."]
    }
    if (fastq2Md5 && !(fastq2Md5 ==~ /^[a-f0-9]{32}$/)) {
        return [error: "Invalid fastq_2_md5 '${fastq2Md5}' for sample '${sampleId}': expected 32 lowercase hex characters."]
    }

    def remote1 = isRemoteUri(fastq1)
    def remote2 = fastq2 ? isRemoteUri(fastq2) : remote1
    if (remote1 != remote2) {
        return [error: "Mixed local and remote FASTQ paths for sample '${sampleId}' are not supported."]
    }

    return [
        sample_id      : sampleId,
        fastq_1        : fastq1,
        fastq_2        : fastq2,
        fastq_1_md5    : fastq1Md5,
        fastq_2_md5    : fastq2Md5,
        platform       : platform,
        assay          : assay,
        batch_id       : batchId,
        collection_date: collectionDate,
        pdst_file      : pdstFile,
        is_remote      : remote1,
        is_legacy      : isLegacy,
    ]
}

workflow VALIDATE_SAMPLESHEET {
    take:
    ch_samplesheet   // channel: path(samplesheet.csv)
    val_allow_legacy // boolean
    val_limit        // integer or null

    main:
    ch_validated = ch_samplesheet
        .splitCsv(header: true, strip: true)
        .toList()
        .flatMap { rows ->
            if (rows.isEmpty()) {
                error "Samplesheet is empty: at least one sample row is required."
            }
            def seen = new LinkedHashSet<String>()
            def parsed = rows.collect { row -> parseSamplesheetRow(row, seen, val_allow_legacy) }
            def firstErr = parsed.find { rec -> rec.error }
            if (firstErr) {
                error firstErr.error
            }
            if (parsed.any { rec -> rec.is_legacy }) {
                log.warn "DEPRECATION: Legacy 3-column samplesheet detected. Please migrate to Samplesheet v1 (sample_id,fastq_1,fastq_2,platform,assay,batch_id)."
            }
            if (val_limit != null && (val_limit as int) > 0) {
                parsed = parsed.take(val_limit as int)
            }
            return parsed
        }

    ch_branched = ch_validated.branch { rec ->
        remote: rec.is_remote
        local : !rec.is_remote
    }

    ch_local_reads = ch_branched.local.map { rec ->
        def r1 = resolveLocalFastq(rec.fastq_1 as String, projectDir)
        if (!r1) {
            error "Input FASTQ file not found: '${rec.fastq_1}' (checked working directory and '${projectDir}')"
        }
        if (rec.fastq_2) {
            def r2 = resolveLocalFastq(rec.fastq_2 as String, projectDir)
            if (!r2) {
                error "Input FASTQ file not found: '${rec.fastq_2}' (checked working directory and '${projectDir}')"
            }
            return tuple(rec.sample_id as String, [r1, r2])
        }
        return tuple(rec.sample_id as String, [r1])
    }

    ch_remote_reads = ch_branched.remote.map { rec ->
        tuple(
            rec.sample_id as String,
            rec.fastq_1 as String,
            rec.fastq_2 as String,
            rec.fastq_1_md5 as String,
            rec.fastq_2_md5 as String
        )
    }

    ch_metadata = ch_validated.map { rec ->
        tuple(
            rec.sample_id as String,
            [
                sample_id      : rec.sample_id,
                batch_id       : rec.batch_id,
                platform       : rec.platform,
                assay          : rec.assay,
                collection_date: rec.collection_date,
                pdst_file      : rec.pdst_file,
            ]
        )
    }

    emit:
    local_reads  = ch_local_reads
    remote_reads = ch_remote_reads
    metadata     = ch_metadata
}
