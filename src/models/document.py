"""Document data models for layout-aware PDF representation."""

from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from datetime import datetime


class Alignment(Enum):
    """Text alignment options."""
    LEFT = 0
    CENTER = 1
    RIGHT = 2
    JUSTIFY = 3


class BlockType(Enum):
    """Types of text blocks."""
    PARAGRAPH = "paragraph"
    HEADING = "heading"
    CAPTION = "caption"
    FOOTNOTE = "footnote"
    TABLE_CELL = "table_cell"
    LIST_ITEM = "list_item"
    TITLE = "title"


class LayoutType(Enum):
    """Page layout types."""
    SINGLE_COLUMN = "single_column"
    MULTI_COLUMN = "multi_column"
    MIXED = "mixed"
    UNKNOWN = "unknown"


class RegionType(Enum):
    """Layout region types detected by CV models."""
    TEXT = "text"
    TITLE = "title"
    TABLE = "table"
    LIST = "list"
    FIGURE = "figure"
    IMAGE = "image"
    CAPTION = "caption"
    HEADER = "header"
    FOOTER = "footer"


@dataclass
class BoundingBox:
    """Bounding box with coordinates."""
    x0: float
    y0: float
    x1: float
    y1: float

    @property
    def width(self) -> float:
        """Get width of bounding box."""
        return self.x1 - self.x0

    @property
    def height(self) -> float:
        """Get height of bounding box."""
        return self.y1 - self.y0

    @property
    def area(self) -> float:
        """Get area of bounding box."""
        return self.width * self.height

    def to_rect(self) -> Tuple[float, float, float, float]:
        """Convert to PyMuPDF rect format."""
        return (self.x0, self.y0, self.x1, self.y1)

    def to_dict(self) -> Dict[str, float]:
        """Convert to dictionary."""
        return {
            "x0": self.x0,
            "y0": self.y0,
            "x1": self.x1,
            "y1": self.y1,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, float]) -> "BoundingBox":
        """Create from dictionary."""
        return cls(
            x0=data["x0"],
            y0=data["y0"],
            x1=data["x1"],
            y1=data["y1"],
        )


@dataclass
class LayoutRegion:
    """Region detected by layout analysis model."""
    region_type: RegionType
    bbox: BoundingBox
    confidence: float
    text: Optional[str] = None

    def is_translatable(self) -> bool:
        """Check if this region should be translated."""
        # Skip images and figures (no OCR scope)
        return self.region_type not in [RegionType.IMAGE, RegionType.FIGURE]


@dataclass
class TextBlock:
    """Text block with spatial and stylistic metadata."""
    id: str
    page_num: int
    bbox: BoundingBox
    text: str
    font_name: str
    font_size: float
    font_color: Tuple[float, float, float]
    alignment: Alignment
    is_bold: bool
    is_italic: bool
    rotation: float
    language: str
    block_type: BlockType
    is_translatable: bool = True

    # Translation metadata
    translated_text: Optional[str] = None
    translation_length_ratio: Optional[float] = None
    glossary_terms: List[str] = field(default_factory=list)
    expected_expansion_ratio: Optional[float] = None

    # Reconstruction metadata
    shrinking_percentage: Optional[float] = None
    final_font_size: Optional[float] = None
    overflow: bool = False

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for JSON serialization."""
        return {
            "id": self.id,
            "page_num": self.page_num,
            "bbox": self.bbox.to_dict(),
            "text": self.text,
            "font_name": self.font_name,
            "font_size": self.font_size,
            "font_color": self.font_color,
            "alignment": self.alignment.name,
            "is_bold": self.is_bold,
            "is_italic": self.is_italic,
            "rotation": self.rotation,
            "language": self.language,
            "block_type": self.block_type.value,
            "is_translatable": self.is_translatable,
            "translated_text": self.translated_text,
            "translation_length_ratio": self.translation_length_ratio,
            "glossary_terms": self.glossary_terms,
            "expected_expansion_ratio": self.expected_expansion_ratio,
            "shrinking_percentage": self.shrinking_percentage,
            "final_font_size": self.final_font_size,
            "overflow": self.overflow,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "TextBlock":
        """Create from dictionary."""
        return cls(
            id=data["id"],
            page_num=data["page_num"],
            bbox=BoundingBox.from_dict(data["bbox"]),
            text=data["text"],
            font_name=data["font_name"],
            font_size=data["font_size"],
            font_color=tuple(data["font_color"]),
            alignment=Alignment[data["alignment"]],
            is_bold=data["is_bold"],
            is_italic=data["is_italic"],
            rotation=data["rotation"],
            language=data["language"],
            block_type=BlockType(data["block_type"]),
            is_translatable=data.get("is_translatable", True),
            translated_text=data.get("translated_text"),
            translation_length_ratio=data.get("translation_length_ratio"),
            glossary_terms=data.get("glossary_terms", []),
            expected_expansion_ratio=data.get("expected_expansion_ratio"),
            shrinking_percentage=data.get("shrinking_percentage"),
            final_font_size=data.get("final_font_size"),
            overflow=data.get("overflow", False),
        )


@dataclass
class TableCell:
    """Table cell with content and position."""
    row: int
    col: int
    text: str
    bbox: BoundingBox
    rowspan: int = 1
    colspan: int = 1

    # Translation metadata
    translated_text: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "row": self.row,
            "col": self.col,
            "text": self.text,
            "bbox": self.bbox.to_dict(),
            "rowspan": self.rowspan,
            "colspan": self.colspan,
            "translated_text": self.translated_text,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "TableCell":
        """Create from dictionary."""
        return cls(
            row=data["row"],
            col=data["col"],
            text=data["text"],
            bbox=BoundingBox.from_dict(data["bbox"]),
            rowspan=data.get("rowspan", 1),
            colspan=data.get("colspan", 1),
            translated_text=data.get("translated_text"),
        )


@dataclass
class Table:
    """Table structure with cells."""
    bbox: BoundingBox
    cells: List[List[TableCell]]

    @property
    def row_count(self) -> int:
        """Get number of rows."""
        return len(self.cells)

    @property
    def col_count(self) -> int:
        """Get number of columns."""
        return len(self.cells[0]) if self.cells else 0

    def all_cells(self) -> List[TableCell]:
        """Get flattened list of all cells."""
        return [cell for row in self.cells for cell in row]

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "bbox": self.bbox.to_dict(),
            "cells": [[cell.to_dict() for cell in row] for row in self.cells],
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Table":
        """Create from dictionary."""
        return cls(
            bbox=BoundingBox.from_dict(data["bbox"]),
            cells=[[TableCell.from_dict(cell) for cell in row] for row in data["cells"]],
        )


@dataclass
class ImageBlock:
    """Image or figure in the document."""
    bbox: BoundingBox
    image_path: Optional[str] = None
    image_data: Optional[bytes] = None

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "bbox": self.bbox.to_dict(),
            "image_path": self.image_path,
            # Don't serialize image_data to JSON
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ImageBlock":
        """Create from dictionary."""
        return cls(
            bbox=BoundingBox.from_dict(data["bbox"]),
            image_path=data.get("image_path"),
        )


@dataclass
class Page:
    """Single page with layout elements."""
    page_num: int
    width: float
    height: float
    text_blocks: List[TextBlock] = field(default_factory=list)
    tables: List[Table] = field(default_factory=list)
    images: List[ImageBlock] = field(default_factory=list)
    detected_regions: List[LayoutRegion] = field(default_factory=list)
    layout_type: LayoutType = LayoutType.UNKNOWN

    def get_translatable_blocks(self) -> List[TextBlock]:
        """Get only translatable text blocks."""
        return [block for block in self.text_blocks if block.is_translatable]

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "page_num": self.page_num,
            "width": self.width,
            "height": self.height,
            "text_blocks": [block.to_dict() for block in self.text_blocks],
            "tables": [table.to_dict() for table in self.tables],
            "images": [img.to_dict() for img in self.images],
            "layout_type": self.layout_type.value,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Page":
        """Create from dictionary."""
        return cls(
            page_num=data["page_num"],
            width=data["width"],
            height=data["height"],
            text_blocks=[TextBlock.from_dict(block) for block in data["text_blocks"]],
            tables=[Table.from_dict(table) for table in data["tables"]],
            images=[ImageBlock.from_dict(img) for img in data["images"]],
            layout_type=LayoutType(data.get("layout_type", "unknown")),
        )


@dataclass
class Document:
    """PDF document with extracted structure."""
    id: str
    file_path: Path
    pages: List[Page]
    metadata: Dict[str, Any] = field(default_factory=dict)
    language_source: str = "auto"
    language_target: str = ""

    @property
    def page_count(self) -> int:
        """Get number of pages."""
        return len(self.pages)

    @property
    def all_text_blocks(self) -> List[TextBlock]:
        """Get all text blocks from all pages."""
        return [block for page in self.pages for block in page.text_blocks]

    @property
    def all_translatable_blocks(self) -> List[TextBlock]:
        """Get all translatable text blocks."""
        return [block for page in self.pages for block in page.get_translatable_blocks()]

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for JSON serialization."""
        return {
            "id": self.id,
            "file_path": str(self.file_path),
            "pages": [page.to_dict() for page in self.pages],
            "metadata": self.metadata,
            "language_source": self.language_source,
            "language_target": self.language_target,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Document":
        """Create from dictionary."""
        return cls(
            id=data["id"],
            file_path=Path(data["file_path"]),
            pages=[Page.from_dict(page) for page in data["pages"]],
            metadata=data.get("metadata", {}),
            language_source=data.get("language_source", "auto"),
            language_target=data.get("language_target", ""),
        )

    def save_to_json(self, output_path: Path) -> None:
        """Save document to JSON file."""
        import json
        output_path.write_text(json.dumps(self.to_dict(), indent=2))

    @classmethod
    def load_from_json(cls, input_path: Path) -> "Document":
        """Load document from JSON file."""
        import json
        data = json.loads(input_path.read_text())
        return cls.from_dict(data)
