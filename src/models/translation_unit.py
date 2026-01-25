"""Translation unit data models."""

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class TableContext:
    """Context for table cell translation."""
    is_table_cell: bool
    row_index: int
    col_index: int
    total_rows: int
    total_cols: int
    preserve_structure: bool = True


@dataclass
class TranslationUnit:
    """Unit for translation with context and constraints."""
    id: str
    source_text: str
    context_before: str
    context_after: str
    max_chars: Optional[int]  # Length constraint
    min_chars: Optional[int]
    glossary_terms: Dict[str, str]  # term -> translation
    preserve_formatting: bool
    table_context: Optional[TableContext] = None
    source_lang: str = "auto"
    target_lang: str = ""

    # Metadata
    block_id: str = ""
    page_num: int = 0

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "id": self.id,
            "source_text": self.source_text,
            "context_before": self.context_before,
            "context_after": self.context_after,
            "max_chars": self.max_chars,
            "min_chars": self.min_chars,
            "glossary_terms": self.glossary_terms,
            "preserve_formatting": self.preserve_formatting,
            "table_context": self.table_context.__dict__ if self.table_context else None,
            "source_lang": self.source_lang,
            "target_lang": self.target_lang,
            "block_id": self.block_id,
            "page_num": self.page_num,
        }


@dataclass
class TranslationResult:
    """Translation result with metadata."""
    unit_id: str
    translated_text: str
    actual_length: int
    tokens_used: int
    confidence_score: float
    warnings: List[str] = field(default_factory=list)

    # Additional metadata
    model: str = ""
    temperature: float = 0.3
    processing_time_ms: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "unit_id": self.unit_id,
            "translated_text": self.translated_text,
            "actual_length": self.actual_length,
            "tokens_used": self.tokens_used,
            "confidence_score": self.confidence_score,
            "warnings": self.warnings,
            "model": self.model,
            "temperature": self.temperature,
            "processing_time_ms": self.processing_time_ms,
        }

    @property
    def has_warnings(self) -> bool:
        """Check if translation has warnings."""
        return len(self.warnings) > 0

    def add_warning(self, warning: str) -> None:
        """Add a warning message."""
        self.warnings.append(warning)
