"""Stage 1: Layout-aware extraction."""

from pathlib import Path
from typing import Any, Dict, List

from ..extractors.pymupdf_extractor import PyMuPDFExtractor
from ..models.document import Document, LayoutRegion, Page, RegionType, TextBlock
from .base import BaseStage


class ExtractionStage(BaseStage):
    """Stage 1: Layout-aware extraction with CV models (fallback to PyMuPDF)."""

    def __init__(self, config: Dict[str, Any], storage: Any):
        """Initialize extraction stage."""
        super().__init__(config, storage)

        # Choose extractor based on config
        extractor_type = config.get("layout_model", "pymupdf_fallback")

        if extractor_type == "pymupdf_fallback" or extractor_type == "pymupdf":
            self.extractor = PyMuPDFExtractor(config)
        else:
            # Future: LayoutLMv3, Detectron2, YOLO extractors
            self.logger.warning(
                f"Layout model '{extractor_type}' not implemented, falling back to PyMuPDF"
            )
            self.extractor = PyMuPDFExtractor(config)

        self.skip_image_text = config.get("skip_image_text", True)

    async def execute(self, pdf_path: Path) -> Document:
        """
        Extract structured document with layout info.

        Args:
            pdf_path: Path to PDF file

        Returns:
            Document with extracted structure
        """
        self.logger.info(f"Extracting PDF: {pdf_path}")

        # Extract document
        doc = self.extractor.extract(pdf_path)

        # Post-process: mark image text as non-translatable
        if self.skip_image_text:
            doc = self._mark_image_text_non_translatable(doc)

        # Group text blocks for better context
        for page in doc.pages:
            page.text_blocks = self._group_nearby_blocks(page.text_blocks)

        # Save checkpoint
        self.save_checkpoint(doc.id, doc.to_dict())

        self.logger.info(
            f"Extraction complete: {doc.page_count} pages, "
            f"{len(doc.all_text_blocks)} text blocks, "
            f"{len(doc.all_translatable_blocks)} translatable"
        )

        return doc

    def validate_input(self, pdf_path: Path) -> bool:
        """Validate PDF file exists and is readable."""
        if not isinstance(pdf_path, Path):
            pdf_path = Path(pdf_path)

        if not pdf_path.exists():
            self.logger.error(f"PDF file not found: {pdf_path}")
            return False

        if not pdf_path.suffix.lower() == ".pdf":
            self.logger.error(f"File is not a PDF: {pdf_path}")
            return False

        return True

    def _mark_image_text_non_translatable(self, doc: Document) -> Document:
        """
        Mark text blocks that overlap with images as non-translatable.

        This implements the "skip image text" requirement - we don't translate
        text that's embedded in images (no OCR scope).
        """
        for page in doc.pages:
            for text_block in page.text_blocks:
                # Check if text block overlaps with any image
                for image in page.images:
                    if self._boxes_overlap(text_block.bbox, image.bbox):
                        text_block.is_translatable = False
                        self.logger.debug(
                            f"Marked block {text_block.id} as non-translatable "
                            f"(overlaps with image)"
                        )
                        break

        return doc

    def _boxes_overlap(self, box1, box2) -> bool:
        """Check if two bounding boxes overlap."""
        # No overlap if one box is completely to the left/right/above/below the other
        if box1.x1 < box2.x0 or box2.x1 < box1.x0:
            return False
        if box1.y1 < box2.y0 or box2.y1 < box1.y0:
            return False
        return True

    def _group_nearby_blocks(self, text_blocks: List[TextBlock]) -> List[TextBlock]:
        """
        Group text blocks that are spatially close for better context.

        This is a simple grouping - more sophisticated grouping can be added later.
        For now, we just sort blocks by vertical position (reading order).
        """
        # Sort by y-coordinate (top to bottom), then x-coordinate (left to right)
        sorted_blocks = sorted(
            text_blocks,
            key=lambda b: (round(b.bbox.y0 / 10) * 10, b.bbox.x0)
        )

        return sorted_blocks

    def _detect_layout_regions(self, page: Page) -> List[LayoutRegion]:
        """
        Detect layout regions using CV model (placeholder for future implementation).

        Currently returns empty list. When LayoutLMv3/Detectron2 is implemented,
        this will detect TEXT, TITLE, TABLE, FIGURE, etc. regions.
        """
        # Future: Implement with LayoutLMv3, Detectron2, or YOLO
        return []
