"""PyMuPDF (fitz) extractor for layout-aware text extraction."""

import uuid
from pathlib import Path
from typing import Any, Dict, List, Tuple

import fitz  # PyMuPDF
import numpy as np

from ..models.document import (
    Alignment,
    BlockType,
    BoundingBox,
    Document,
    ImageBlock,
    LayoutRegion,
    LayoutType,
    Page,
    RegionType,
    Table,
    TableCell,
    TextBlock,
)
from .base_extractor import BaseExtractor


class PyMuPDFExtractor(BaseExtractor):
    """PDF extractor using PyMuPDF (fitz) library."""

    def __init__(self, config: Dict[str, Any]):
        """Initialize PyMuPDF extractor."""
        super().__init__(config)
        self.min_text_height = config.get("min_text_height", 6)
        self.skip_image_text = config.get("skip_image_text", True)
        self.table_detection = config.get("table_detection", True)

    def extract(self, pdf_path: Path) -> Document:
        """Extract structured document from PDF."""
        doc_id = str(uuid.uuid4())
        pdf_doc = fitz.open(str(pdf_path))

        pages = []
        for page_num in range(len(pdf_doc)):
            page = self._extract_page(pdf_doc[page_num], page_num)
            pages.append(page)

        pdf_doc.close()

        document = Document(
            id=doc_id,
            file_path=pdf_path,
            pages=pages,
            metadata={
                "extractor": "pymupdf",
                "page_count": len(pages),
            },
        )

        return document

    def _extract_page(self, fitz_page: fitz.Page, page_num: int) -> Page:
        """Extract single page with all elements."""
        # Get page dimensions
        rect = fitz_page.rect
        width = rect.width
        height = rect.height

        # Extract text blocks with metadata
        text_blocks = self._extract_text_blocks(fitz_page, page_num)

        # Extract images
        images = self._extract_images(fitz_page)

        # Extract tables if enabled
        tables = []
        if self.table_detection:
            tables = self._extract_tables(fitz_page)

        # Detect layout type
        layout_type = self._detect_layout_type(text_blocks, width)

        page = Page(
            page_num=page_num,
            width=width,
            height=height,
            text_blocks=text_blocks,
            tables=tables,
            images=images,
            layout_type=layout_type,
        )

        return page

    def _extract_text_blocks(
        self, fitz_page: fitz.Page, page_num: int
    ) -> List[TextBlock]:
        """Extract text blocks with bounding boxes and font metadata."""
        text_blocks = []

        # Get text with details (dict format includes font info)
        text_dict = fitz_page.get_text("dict")

        for block in text_dict.get("blocks", []):
            # Skip non-text blocks
            if block.get("type") != 0:
                continue

            for line in block.get("lines", []):
                for span in line.get("spans", []):
                    # Skip very small text
                    if span.get("size", 0) < self.min_text_height:
                        continue

                    text = span.get("text", "").strip()
                    if not text:
                        continue

                    # Extract bounding box
                    bbox_tuple = span.get("bbox", (0, 0, 0, 0))
                    bbox = BoundingBox(
                        x0=bbox_tuple[0],
                        y0=bbox_tuple[1],
                        x1=bbox_tuple[2],
                        y1=bbox_tuple[3],
                    )

                    # Extract font metadata
                    font_name = span.get("font", "Unknown")
                    font_size = span.get("size", 12.0)
                    color = span.get("color", 0)
                    flags = span.get("flags", 0)

                    # Parse flags for bold/italic
                    is_bold = bool(flags & 2**4)  # Bit 4 = bold
                    is_italic = bool(flags & 2**1)  # Bit 1 = italic

                    # Convert color (integer) to RGB tuple
                    font_color = self._int_to_rgb(color)

                    # Detect alignment (simple heuristic)
                    alignment = self._detect_alignment(span, line, fitz_page)

                    # Detect block type
                    block_type = self._detect_block_type(span, font_size)

                    # Create text block
                    text_block = TextBlock(
                        id=str(uuid.uuid4()),
                        page_num=page_num,
                        bbox=bbox,
                        text=text,
                        font_name=font_name,
                        font_size=font_size,
                        font_color=font_color,
                        alignment=alignment,
                        is_bold=is_bold,
                        is_italic=is_italic,
                        rotation=0.0,  # PyMuPDF handles rotation in bbox
                        language="auto",
                        block_type=block_type,
                        is_translatable=True,  # Will be updated if in image
                    )

                    text_blocks.append(text_block)

        return text_blocks

    def _extract_images(self, fitz_page: fitz.Page) -> List[ImageBlock]:
        """Extract images from page."""
        images = []
        image_list = fitz_page.get_images()

        for img_index, img_info in enumerate(image_list):
            try:
                xref = img_info[0]
                # Get image bbox
                image_rects = fitz_page.get_image_rects(xref)

                for rect in image_rects:
                    bbox = BoundingBox(
                        x0=rect.x0,
                        y0=rect.y0,
                        x1=rect.x1,
                        y1=rect.y1,
                    )

                    image_block = ImageBlock(bbox=bbox)
                    images.append(image_block)

            except Exception:
                # Skip problematic images
                continue

        return images

    def _extract_tables(self, fitz_page: fitz.Page) -> List[Table]:
        """Extract table structures using PyMuPDF table detection."""
        tables = []

        try:
            # PyMuPDF table detection
            tabs = fitz_page.find_tables()

            for tab in tabs:
                cells = []

                for row_idx in range(tab.row_count):
                    row_cells = []

                    for col_idx in range(tab.col_count):
                        # Extract cell
                        cell_text = tab.extract()[row_idx][col_idx] if tab.extract() else ""
                        cell_bbox = tab.cells[row_idx][col_idx]

                        bbox = BoundingBox(
                            x0=cell_bbox.x0,
                            y0=cell_bbox.y0,
                            x1=cell_bbox.x1,
                            y1=cell_bbox.y1,
                        )

                        table_cell = TableCell(
                            row=row_idx,
                            col=col_idx,
                            text=cell_text,
                            bbox=bbox,
                        )

                        row_cells.append(table_cell)

                    cells.append(row_cells)

                # Get table bounding box
                table_bbox = BoundingBox(
                    x0=tab.bbox.x0,
                    y0=tab.bbox.y0,
                    x1=tab.bbox.x1,
                    y1=tab.bbox.y1,
                )

                table = Table(bbox=table_bbox, cells=cells)
                tables.append(table)

        except Exception:
            # Table detection not available or failed
            pass

        return tables

    def _detect_layout_type(
        self, text_blocks: List[TextBlock], page_width: float
    ) -> LayoutType:
        """Detect single-column vs multi-column layout."""
        if not text_blocks:
            return LayoutType.UNKNOWN

        # Cluster text blocks by x-coordinate
        x_coords = [block.bbox.x0 for block in text_blocks]

        if len(x_coords) < 3:
            return LayoutType.SINGLE_COLUMN

        # Use simple gap detection
        x_sorted = sorted(x_coords)
        gaps = []

        for i in range(1, len(x_sorted)):
            gap = x_sorted[i] - x_sorted[i - 1]
            if gap > page_width * 0.1:  # Significant gap
                gaps.append(gap)

        # If significant gaps exist, likely multi-column
        if len(gaps) > 0 and max(gaps) > page_width * 0.2:
            return LayoutType.MULTI_COLUMN

        return LayoutType.SINGLE_COLUMN

    def _detect_alignment(
        self, span: Dict, line: Dict, page: fitz.Page
    ) -> Alignment:
        """Detect text alignment (simple heuristic)."""
        bbox = span.get("bbox", (0, 0, 0, 0))
        x0 = bbox[0]
        page_width = page.rect.width

        # Simple heuristic based on x position
        if x0 < page_width * 0.1:
            return Alignment.LEFT
        elif x0 > page_width * 0.8:
            return Alignment.RIGHT
        elif page_width * 0.4 < x0 < page_width * 0.6:
            return Alignment.CENTER
        else:
            return Alignment.LEFT

    def _detect_block_type(self, span: Dict, font_size: float) -> BlockType:
        """Detect block type based on font characteristics."""
        flags = span.get("flags", 0)
        is_bold = bool(flags & 2**4)

        # Simple heuristic
        if font_size > 16:
            return BlockType.TITLE
        elif font_size > 14:
            return BlockType.HEADING
        elif font_size < 9:
            return BlockType.FOOTNOTE
        elif is_bold:
            return BlockType.HEADING
        else:
            return BlockType.PARAGRAPH

    def _int_to_rgb(self, color_int: int) -> Tuple[float, float, float]:
        """Convert integer color to RGB tuple (0-1 range)."""
        if color_int == 0:
            return (0.0, 0.0, 0.0)  # Black

        # Extract RGB from integer
        r = ((color_int >> 16) & 0xFF) / 255.0
        g = ((color_int >> 8) & 0xFF) / 255.0
        b = (color_int & 0xFF) / 255.0

        return (r, g, b)

    def supports_tables(self) -> bool:
        """PyMuPDF supports table detection."""
        return True

    def supports_images(self) -> bool:
        """PyMuPDF supports image extraction."""
        return True
