from app.models import RawItem
from app.services.extraction.extraction_schemas import EntityExtractionResult, SourceContext
from app.services.extraction.extraction_validator import validate_entity_result
from app.services.extraction.llm_provider import LLMProvider


def extract_entities(raw_item: RawItem, provider: LLMProvider, source_context: SourceContext) -> EntityExtractionResult:
    return validate_entity_result(raw_item, provider.extract_entities(raw_item, source_context))
