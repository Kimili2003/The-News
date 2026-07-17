# Evaluation System

Step 10 adds backend evaluation and QA hardening for the evidence-backed intelligence system.

The evaluation system is not a fake scoring layer and not a substitute for final QA. It samples real persisted records, runs deterministic checks where possible, stores manual/hybrid review results when semantic judgment is required, and records QA findings for defects that could make unsupported intelligence visible to users.

## Core Rules

- Every sample must reference a real stored target.
- Empty datasets return no samples plus an explanation.
- Mentions/context are not support.
- Secondary reports are not primary evidence.
- Community/forum/social sources can generate signals but cannot directly confirm facts.
- Confidence Score and Signal Score remain separate.
- Ask answers must be grounded in retrieved claims, evidence, sources, graph paths, and evidence usage logs.
- Invalid citations, fake graph paths, unsupported Ask answers, and critical community-signal-as-fact cases create QA findings.

## Tables

- `evaluation_samples`: selected real records for evaluation.
- `evaluation_results`: automated, manual, or hybrid metric results for samples.
- `evaluation_runs`: synchronous evaluation run metadata and counters.
- `qa_findings`: audit/evaluator findings with severity, category, status, and resolution notes.

## Sampling Rules

Sampler methods:

- `sample_recent_events`
- `sample_recent_claims`
- `sample_recent_evidence`
- `sample_recent_ask_runs`
- `sample_recent_graph_traces`
- `sample_low_confidence_high_signal_claims`
- `sample_disputed_claims`
- `sample_claims_with_open_evidence_gaps`
- `sample_community_signal_claims`
- `sample_mentions_evidence`
- `sample_secondary_report_evidence`

Each generated sample includes metadata explaining why it was selected. The sampler must not fabricate event IDs, claim IDs, evidence IDs, Ask run IDs, graph trace IDs, or sources.

## Automated Evaluators

Claim support evaluator:

- Checks claim/evidence/source existence.
- Checks support type semantics.
- Flags mentions/context as invalid support.
- Flags community/forum/social evidence used as factual confirmation.
- Marks hybrid/manual where semantic span judgment is required.

Citation evaluator:

- Checks cited evidence exists.
- Checks evidence was in the retrieved graph trace.
- Checks evidence belongs to the cited claim/event context.
- Rejects mentions/context citations for support-style answer claims.
- Flags fabricated or policy-invalid citations.

Ask answer evaluator:

- Checks `directAnswer` against valid retrieved supporting evidence.
- Requires insufficient-evidence behavior when support is missing.
- Checks EvidenceGaps and source limitations are visible in usage logs.
- Flags high-signal/low-confidence overstatement.

Graph retrieval evaluator:

- Checks trace node/edge IDs point to persisted graph records.
- Checks claim -> evidence -> source path completeness where applicable.
- Flags fake graph paths and raw-article-only source-of-truth markers.

Scoring calibration evaluator:

- Checks community-only claims cannot be high-confidence confirmed.
- Allows high signal and low confidence to coexist.
- Checks open blocking EvidenceGaps cap confidence.
- Checks mentions/context and secondary reports do not inflate confidence.
- Checks confidence/signal separation in ScoreExplanation.

Source policy evaluator:

- Checks SourceRegistry presence.
- Flags prohibited source use.
- Flags community/forum/social sources directly confirming facts.
- Notes derived/copy relationships that require independence review.

QA audit runner:

- Searches production paths for TODO/fake/mock markers, fake citations, fake graph paths, direct LLM boundary risks, confidence/signal mixing, mentions-as-support risk, and community-signal fact-boundary risk.

## Manual Review Form

Manual review records:

- `status`
- `metricName`
- `score`
- `passed`
- `notes`
- `metadata`

Manual review must not overwrite automated results; it adds a separate `manual` result.

## Metric Catalog

Event clustering:

- `event_clustering_accuracy`
- `duplicate_event_rate`
- `false_merge_rate`
- `related_event_precision`

Claim extraction:

- `claim_extraction_precision`
- `claim_grounding_rate`
- `unsupported_claim_rate`
- `community_signal_misclassification_rate`
- `opinion_as_fact_rate`
- `prediction_as_confirmed_rate`

Evidence support:

- `claim_support_accuracy`
- `evidence_span_correctness`
- `support_type_accuracy`
- `mentions_as_support_rate`
- `context_as_support_rate`
- `secondary_as_primary_rate`

Citation:

- `citation_correctness`
- `citation_supports_answer_claim`
- `citation_in_retrieved_path`
- `invalid_citation_rate`

Ask:

- `hallucination_rate`
- `insufficient_evidence_correctness`
- `uncertainty_visibility_rate`
- `contradiction_visibility_rate`
- `evidence_gap_visibility_rate`
- `unsupported_answer_rate`

Scoring:

- `confidence_calibration`
- `signal_confidence_separation`
- `high_signal_low_confidence_correctness`
- `community_only_high_confidence_rate`
- `evidence_gap_penalty_correctness`

Graph:

- `graph_path_validity`
- `evidence_path_completeness`
- `graph_trace_completeness`
- `fake_graph_path_rate`
- `raw_article_only_graph_usage_rate`

Source policy:

- `source_policy_compliance`
- `community_source_fact_confirmation_violation_rate`
- `source_independence_count_accuracy`
- `prohibited_source_ingestion_rate`

## Citation Correctness

A citation is correct only when the cited evidence exists, was retrieved in the graph trace used by the answer, belongs to the cited claim/event context, has support semantics appropriate to the answer sentence, and points to a valid source record. Mentions/context are not support citations. Secondary reports must not be labeled primary evidence.

## Hallucination Definition

An Ask answer is a hallucination when it makes a material factual conclusion that is not supported by retrieved claims/evidence/source records and graph paths, or when it presents signal-only/community evidence as factual confirmation.

## Graph Path Validity

A valid graph path uses persisted `graph_nodes` and `graph_edges` created from structured records. Claim support paths must include claim, evidence, and source records. Fake node IDs, fake edge IDs, raw article text as source of truth, or mentions paths labeled as support are invalid.

## QA Severity Rules

- `critical`: user-facing unsupported fact risk, fake citation, fake graph path, Ask unsupported answer, community source used as factual confirmation, prohibited source used.
- `high`: source policy missing, scoring calibration violation, confidence/signal mixing, hidden blocking EvidenceGap.
- `medium`: manual/hybrid semantic review needed for production claims, derived-source independence risks, suspicious mock/fake markers in production paths.
- `low`: TODOs or boundary-review markers that do not directly create unsupported user-facing intelligence.

## MVP Thresholds

- Event clustering accuracy >80%.
- Claim support accuracy >85%.
- Citation correctness >85%.
- Unsupported inference rate <10%.
- Duplicate event rate <15%.
- Weak signal overstatement critical cases: 0.
- Community signal as fact critical cases: 0.
- Ask AI unsupported answer critical cases: 0.
- Fake graph path critical cases: 0.

## Frontend Scope

Step 10 is backend/API/docs only. A future frontend Evaluation Console should include run list/detail, samples, manual review, QA findings, and metrics summary, but no frontend Step 10 surface was added in this increment.

## Step 12A Topic Evaluation

Topic runs execute lightweight post-report checks and store the result in TopicRun metadata. A clean topic report requires:

- Citations reference persisted Evidence records and include claim/source/raw-item context.
- Report findings do not contain unsupported factual claims beyond cited Evidence-backed records.
- Community signals are labeled signal-only and are not presented as confirmed facts.
- EvidenceGaps and disputed/unclear points remain visible in the report and graph view.
- Graph paths reference structured topic graph nodes/edges and Evidence Graph records where available.
- Seed/fixture markers and non-real lineage are absent from user-facing report, GraphRAG, and graph view payloads.

Critical findings move a TopicRun to `needs_review`; non-critical limitations keep the report available with warnings. Empty or connector-limited runs should return limitations or insufficient-evidence answers, not fabricated citations or graph paths.

Additional Step 12A metrics:

- `topic_citation_correctness`
- `topic_seed_leakage_rate`
- `topic_graph_path_validity`
- `topic_evidence_gap_visibility_rate`
- `topic_community_signal_fact_violation_rate`
- `topic_source_policy_compliance`
