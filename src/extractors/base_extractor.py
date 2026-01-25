"""Base extractor interface for PDF text extraction."""

from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any, Dict

from ..models.document import Document


class BaseExtractor(ABC):
    """Abstract base class for PDF extractors."""

    def __init__(self, config: Dict[str, Any]):
        """
        Initialize extractor with configuration.

        Args:
            config: Extraction configuration
        """
        self.config = config

    @abstractmethod
    def extract(self, pdf_path: Path) -> Document:
        """
        Extract structured document from PDF.

        Args:
            pdf_path: Path to PDF file

        Returns:
            Document with extracted structure
        """
        pass

    @abstractmethod
    def supports_tables(self) -> bool:
        """Check if extractor supports table detection."""
        pass

    @abstractmethod
    def supports_images(self) -> bool:
        """Check if extractor supports image extraction."""
        pass
