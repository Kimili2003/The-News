"""Register allowlisted real sources without ingesting content."""

from pathlib import Path
from sys import path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
path.insert(0, str(BACKEND))

from app.db.session import SessionLocal
from app.models import (
    ClaimStatus,
    EvidenceLevel,
    IngestionMethod,
    Source,
    SourceRegistry,
    SourceReliabilityLedger,
    SourceType,
    TosRiskLevel,
)

ALLOWLIST = [
    {
        "name": "OpenAI News RSS",
        "url": "https://openai.com/news/rss.xml",
        "source_type": SourceType.company,
        "evidence_level": EvidenceLevel.official_statement,
        "domain_expertise": ["AI", "OpenAI"],
        "can_confirm_facts": True,
        "can_generate_signals": False,
        "ingestion_method": IngestionMethod.rss,
        "tos_risk_level": TosRiskLevel.low,
        "confirmation_scope": "own_organization_only",
        "notes": "Allowlisted official RSS source; confirms only its own statements.",
    },
    {
        "name": "arXiv AI API",
        "url": "https://export.arxiv.org/api/query?search_query=cat:cs.AI&start=0&max_results=10",
        "source_type": SourceType.academic,
        "evidence_level": EvidenceLevel.primary_record,
        "domain_expertise": ["AI research"],
        "can_confirm_facts": True,
        "can_generate_signals": False,
        "ingestion_method": IngestionMethod.api,
        "tos_risk_level": TosRiskLevel.low,
        "confirmation_scope": "paper_metadata_and_claims_only",
        "notes": "Allowlisted API source for research paper metadata and abstracts.",
    },
    {
        "name": "OpenAI Python GitHub Releases",
        "url": "https://github.com/openai/openai-python",
        "source_type": SourceType.github,
        "evidence_level": EvidenceLevel.primary_record,
        "domain_expertise": ["developer tooling", "repository activity"],
        "can_confirm_facts": True,
        "can_generate_signals": True,
        "ingestion_method": IngestionMethod.api,
        "tos_risk_level": TosRiskLevel.low,
        "confirmation_scope": "repository_activity_only",
        "notes": "Allowlisted GitHub releases source; repository activity only.",
    },
    {
        "name": "Hacker News API",
        "url": "https://hacker-news.firebaseio.com/v0/topstories.json",
        "source_type": SourceType.forum,
        "evidence_level": EvidenceLevel.community_signal,
        "domain_expertise": ["developer community"],
        "can_confirm_facts": False,
        "can_generate_signals": True,
        "ingestion_method": IngestionMethod.api,
        "tos_risk_level": TosRiskLevel.low,
        "confirmation_scope": "signal_only",
        "notes": "Allowlisted community source; never confirms facts.",
    },
]


def upsert_source(db, config: dict) -> Source:
    source = db.query(Source).filter(Source.url == config["url"]).first()
    if source is None:
        source = Source(
            name=config["name"],
            url=config["url"],
            source_type=config["source_type"],
            reliability_score=70,
            domain_expertise=config["domain_expertise"],
            description=config["notes"],
            extra_metadata={"allowlisted": True, "realDataBootstrap": True},
        )
        db.add(source)
        db.flush()
    else:
        source.name = config["name"]
        source.source_type = config["source_type"]
        source.domain_expertise = config["domain_expertise"]
        source.extra_metadata = {
            **(source.extra_metadata or {}),
            "allowlisted": True,
            "realDataBootstrap": True,
        }

    registry = source.registry
    if registry is None:
        registry = SourceRegistry(
            source_id=source.id, source_type=config["source_type"]
        )
        db.add(registry)
    registry.source_type = config["source_type"]
    registry.evidence_level = config["evidence_level"]
    registry.domain_expertise = config["domain_expertise"]
    registry.reliability_prior = source.reliability_score
    registry.can_confirm_facts = config["can_confirm_facts"]
    registry.can_generate_signals = config["can_generate_signals"]
    registry.requires_corroboration = not config["can_confirm_facts"]
    registry.max_claim_status_allowed = (
        ClaimStatus.confirmed if config["can_confirm_facts"] else ClaimStatus.unverified
    )
    registry.confirmation_scope = config["confirmation_scope"]
    registry.ingestion_method = config["ingestion_method"]
    registry.tos_risk_level = config["tos_risk_level"]
    registry.notes = config["notes"]
    db.flush()

    if not source.reliability_ledger_entries:
        db.add(
            SourceReliabilityLedger(
                source_id=source.id,
                domain=", ".join(config["domain_expertise"]),
                historical_accuracy=0,
                correction_rate=0,
                primary_source_citation_rate=0,
                contradiction_rate=0,
                signal_usefulness=0,
                sample_size=0,
                confidence_interval=0,
                notes="Initialized by real-source bootstrap; update after evaluation.",
            )
        )
    return source


def main() -> None:
    db = SessionLocal()
    try:
        sources = [upsert_source(db, config) for config in ALLOWLIST]
        db.commit()
        print(
            f"Registered {len(sources)} allowlisted real sources. No ingestion was run."
        )
    finally:
        db.close()


if __name__ == "__main__":
    main()
