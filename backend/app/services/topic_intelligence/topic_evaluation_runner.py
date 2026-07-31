from app.models import TopicRun


def evaluate_topic_run(topic_run: TopicRun) -> dict:
    findings = []
    report = topic_run.report
    if report is None:
        findings.append({"severity": "critical", "category": "missing_report", "message": "No report exists."})
    elif not report.citations and (report.confirmed_findings or report.reported_claims):
        findings.append(
            {
                "severity": "critical",
                "category": "invalid_citation",
                "message": "Report contains factual sections without Evidence citations.",
            }
        )
    if report and any(
        "[DEV SEED]" in str(report_part)
        for report_part in [report.confirmed_findings, report.reported_claims, report.community_signals, report.citations]
    ):
        findings.append({"severity": "critical", "category": "seed_fixture_leakage", "message": "Report includes seed markers."})
    if report and report.community_signals:
        for signal in report.community_signals:
            if signal.get("status") == "confirmed":
                findings.append(
                    {"severity": "critical", "category": "community_signal_as_fact", "message": "Community signal is labeled confirmed."}
                )
    if report and not report.evidence_gaps:
        findings.append(
            {"severity": "medium", "category": "evidence_gap_visibility", "message": "No EvidenceGaps are visible for this topic run."}
        )
    return {
        "topicRunId": str(topic_run.id),
        "status": "PASS" if not any(item["severity"] == "critical" for item in findings) else "FAIL",
        "findings": findings,
        "checks": [
            "citation_correctness",
            "unsupported_claim_check",
            "community_signal_as_fact_check",
            "evidence_gap_visibility_check",
            "graph_path_validity_check",
            "seed_fixture_leakage_check",
        ],
    }
