from dataclasses import dataclass
from pathlib import Path

from sqlalchemy.orm import Session

from app.models import QAFindingCategory, QAFindingSeverity
from app.services.evaluation.source_policy_evaluator import create_qa_finding


@dataclass(frozen=True)
class AuditRule:
    pattern: str
    category: QAFindingCategory
    severity: QAFindingSeverity
    title: str
    description: str


AUDIT_RULES = [
    AuditRule(
        "TODO",
        QAFindingCategory.fake_implementation,
        QAFindingSeverity.low,
        "TODO in production path",
        "TODO placeholders in production paths require review before release.",
    ),
    AuditRule(
        "fake citation",
        QAFindingCategory.invalid_citation,
        QAFindingSeverity.critical,
        "Fake citation marker",
        "Production code must not fabricate citations.",
    ),
    AuditRule(
        "fake graph",
        QAFindingCategory.graph_path_invalid,
        QAFindingSeverity.critical,
        "Fake graph marker",
        "Production code must not fabricate graph paths.",
    ),
    AuditRule(
        "mock",
        QAFindingCategory.fake_implementation,
        QAFindingSeverity.medium,
        "Mock marker in production path",
        "Mocks must remain in tests/fixtures, not production behavior.",
    ),
    AuditRule(
        "LLMProvider(",
        QAFindingCategory.fake_implementation,
        QAFindingSeverity.high,
        "Direct LLM provider construction",
        "Extraction should use injected/default LLMProvider boundaries.",
    ),
    AuditRule(
        "confidence_score = signal_score",
        QAFindingCategory.confidence_signal_mix,
        QAFindingSeverity.critical,
        "Confidence/signal assignment mix",
        "Confidence Score and Signal Score must remain separate.",
    ),
    AuditRule(
        "support_type == SupportType.mentions",
        QAFindingCategory.unsupported_claim,
        QAFindingSeverity.medium,
        "Mentions support check",
        "Mentions must not be promoted to factual support.",
    ),
    AuditRule(
        "community_signal",
        QAFindingCategory.community_signal_as_fact,
        QAFindingSeverity.low,
        "Community signal usage",
        "Community signal production usage should be reviewed for fact-confirmation boundaries.",
    ),
]


def run_qa_audit(db: Session, root: Path | None = None) -> list:
    repo_root = root or Path(__file__).resolve().parents[4]
    production_roots = [
        repo_root / "backend" / "app" / "services",
        repo_root / "backend" / "app" / "api",
        repo_root / "backend" / "app" / "models",
        repo_root / "frontend" / "app",
        repo_root / "frontend" / "components",
        repo_root / "frontend" / "lib",
    ]
    findings = []
    for base in production_roots:
        if not base.exists():
            continue
        for path in base.rglob("*"):
            if path.is_dir() or "__pycache__" in path.parts or path.name.endswith((".pyc", ".png")) or ".test." in path.name:
                continue
            try:
                text = path.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                continue
            for line_number, line in enumerate(text.splitlines(), start=1):
                lowered = line.lower()
                for rule in AUDIT_RULES:
                    if rule.pattern.lower() in lowered:
                        finding = create_qa_finding(
                            db,
                            rule.severity,
                            rule.category,
                            rule.title,
                            f"{rule.description} Matched `{rule.pattern}` at line {line_number}.",
                            affected_file=str(path.relative_to(repo_root)),
                        )
                        findings.append(finding)
    db.flush()
    return findings
