include { EXTRACT_H37RV_QC_REF; H37RV_QC_ALIGN    } from '../../../modules/h37rv_qc_metrics'
include { KRAKEN2_BUILD_TEST_DB; KRAKEN2_CONTAMINATION } from '../../../modules/kraken2'
include { QC_GATE_EVAL                            } from '../../../modules/qc_gate_eval'

workflow QC_GATE {
    take:
    ch_trimmed_reads  // channel: tuple val(sample_id), path(reads)
    ch_fastp_json     // channel: path(<sample_id>.fastp.json)
    val_kraken2_db    // string path or null
    val_build_test_db // boolean

    main:
    ch_versions = Channel.empty()

    EXTRACT_H37RV_QC_REF()
    ch_versions = ch_versions.mix(EXTRACT_H37RV_QC_REF.out.versions)

    H37RV_QC_ALIGN(ch_trimmed_reads)
    ch_versions = ch_versions.mix(H37RV_QC_ALIGN.out.versions.first())

    ch_fastp_keyed = ch_fastp_json.map { fp ->
        def sid = fp.name.replaceFirst(/\.fastp\.json$/, '')
        tuple(sid, fp)
    }

    if (val_kraken2_db) {
        ch_k2_db = Channel.value(file(val_kraken2_db, checkIfExists: true))
        KRAKEN2_CONTAMINATION(ch_trimmed_reads, ch_k2_db)
        ch_k2_reports = KRAKEN2_CONTAMINATION.out.report
        ch_versions = ch_versions.mix(KRAKEN2_CONTAMINATION.out.versions.first())
    } else if (val_build_test_db) {
        KRAKEN2_BUILD_TEST_DB(EXTRACT_H37RV_QC_REF.out.targets_fasta)
        ch_versions = ch_versions.mix(KRAKEN2_BUILD_TEST_DB.out.versions)
        KRAKEN2_CONTAMINATION(ch_trimmed_reads, KRAKEN2_BUILD_TEST_DB.out.db)
        ch_k2_reports = KRAKEN2_CONTAMINATION.out.report
        ch_versions = ch_versions.mix(KRAKEN2_CONTAMINATION.out.versions.first())
    } else {
        ch_k2_reports = ch_trimmed_reads.map { sample_id, _reads ->
            tuple(sample_id, [])
        }
    }

    ch_gate_input = H37RV_QC_ALIGN.out.metrics_json
        .join(ch_fastp_keyed, by: 0)
        .join(ch_k2_reports, by: 0)

    ch_eval_gate_script = Channel.value(file("${projectDir}/scripts/evaluate_qc_gate.py", checkIfExists: true))
    QC_GATE_EVAL(ch_gate_input, ch_eval_gate_script)

    // Gate channel: PASS/WARN continue to interpretation; FAIL bypasses TB-Profiler
    ch_routed = ch_trimmed_reads
        .join(QC_GATE_EVAL.out.decision, by: 0)
        .map { sample_id, reads, decision_file ->
            def decision = new groovy.json.JsonSlurper().parseText(decision_file.text)
            tuple(sample_id, reads, decision.status as String, decision_file)
        }
        .branch { row ->
            passed: row[2] in ['PASS', 'WARN']
            failed: row[2] == 'FAIL'
        }

    ch_passed_reads = ch_routed.passed.map { sample_id, reads, _status, _decision ->
        tuple(sample_id, reads)
    }

    ch_failed_ids = ch_routed.failed.map { sample_id, _reads, _status, decision_file ->
        tuple(sample_id, decision_file)
    }

    emit:
    passed_reads   = ch_passed_reads
    failed_samples = ch_failed_ids
    decisions      = QC_GATE_EVAL.out.decision
    flagstat       = H37RV_QC_ALIGN.out.flagstat
    reference_info = EXTRACT_H37RV_QC_REF.out.reference_info
    versions       = ch_versions
}
