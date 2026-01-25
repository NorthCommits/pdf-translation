"""Template-based PDF reconstructor using original PDF."""

from pathlib import Path
from typing import Any, Dict

import fitz  # PyMuPDF

from ..models.document import Alignment, Document, Page, TextBlock
from .shrinking_calculator import ShrinkingCalculator


class TemplateReconstructor:
    """Reconstructs PDF using original as template, replacing only text."""

    def __init__(self, config: Dict[str, Any]):
        """
        Initialize template reconstructor.

        Args:
            config: Reconstruction configuration
        """
        self.config = config
        self.shrinking_config = config.get("shrinking", {})
        self.shrinking_calculator = ShrinkingCalculator(self.shrinking_config)

        self.use_original_as_template = config.get("use_original_as_template", True)
        self.fallback_font = config.get("fallback_font", "Arial")

    def reconstruct(
        self, original_pdf_path: Path, doc: Document, output_path: Path
    ) -> Path:
        """
        Reconstruct PDF with translated text using original as template.

        Args:
            original_pdf_path: Path to original PDF
            doc: Document with translated text
            output_path: Path for output PDF

        Returns:
            Path to generated PDF
        """
        # Ensure output directory exists
        output_path.parent.mkdir(parents=True, exist_ok=True)

        if self.use_original_as_template:
            return self._reconstruct_with_template(
                original_pdf_path, doc, output_path
            )
        else:
            return self._reconstruct_from_scratch(doc, output_path)

    def _reconstruct_with_template(
        self, original_pdf_path: Path, doc: Document, output_path: Path
    ) -> Path:
        """
        Reconstruct using original PDF as template.

        This preserves all images, graphics, and backgrounds.
        """
        # Open original PDF
        pdf = fitz.open(str(original_pdf_path))

        for page_idx, page_data in enumerate(doc.pages):
            if page_idx >= len(pdf):
                break

            page = pdf[page_idx]

            # First pass: calculate shrinking for all blocks
            for block in page_data.text_blocks:
                if not block.is_translatable or not block.translated_text:
                    continue

                shrinking_pct, new_font_size = (
                    self.shrinking_calculator.calculate_for_block(block)
                )

                # Store for metrics
                block.shrinking_percentage = shrinking_pct
                block.final_font_size = new_font_size

                # Check if text will overflow even at minimum size
                if new_font_size <= self.shrinking_calculator.minimum_font_size:
                    if len(block.translated_text) > len(block.text) * 1.5:
                        block.overflow = True

            # Second pass: redact original text
            for block in page_data.text_blocks:
                if not block.is_translatable or not block.translated_text:
                    continue

                # Redact original text
                try:
                    page.add_redact_annot(block.bbox.to_rect())
                except Exception as e:
                    # Skip if redaction fails
                    continue

            # Apply all redactions at once
            try:
                page.apply_redactions()
            except Exception:
                # If redaction fails, try alternative approach
                pass

            # Third pass: insert translated text
            for block in page_data.text_blocks:
                if not block.is_translatable or not block.translated_text:
                    continue

                # Insert with calculated font size
                self._insert_text_block(page, block)

        # Save modified PDF
        try:
            pdf.save(
                str(output_path),
                garbage=4,  # Garbage collection level
                deflate=True,  # Compress
            )
        finally:
            pdf.close()

        return output_path

    def _insert_text_block(self, page: fitz.Page, block: TextBlock) -> None:
        """
        Insert translated text block into page.

        Args:
            page: PyMuPDF page
            block: Text block with translated text
        """
        # Get alignment constant
        align_map = {
            Alignment.LEFT: 0,
            Alignment.CENTER: 1,
            Alignment.RIGHT: 2,
            Alignment.JUSTIFY: 3,
        }
        align_value = align_map.get(block.alignment, 0)

        # Convert color to integer
        color_int = self._rgb_to_int(block.font_color)

        try:
            # Insert text using textbox
            rc = page.insert_textbox(
                block.bbox.to_rect(),
                block.translated_text,
                fontname=self._get_font_name(block.font_name),
                fontsize=block.final_font_size or block.font_size,
                color=block.font_color,
                align=align_value,
            )

            # Check if text fit
            if rc < 0:
                # Text didn't fit - flag for feedback
                block.overflow = True

        except Exception as e:
            # Fallback: try with default font
            try:
                rc = page.insert_textbox(
                    block.bbox.to_rect(),
                    block.translated_text,
                    fontname=self.fallback_font,
                    fontsize=block.final_font_size or block.font_size,
                    align=align_value,
                )

                if rc < 0:
                    block.overflow = True

            except Exception:
                # Ultimate fallback: just draw text at position
                try:
                    page.insert_text(
                        (block.bbox.x0, block.bbox.y0 + block.font_size),
                        block.translated_text,
                        fontsize=block.final_font_size or block.font_size,
                    )
                except Exception:
                    # Give up on this block
                    pass

    def _reconstruct_from_scratch(
        self, doc: Document, output_path: Path
    ) -> Path:
        """
        Reconstruct PDF from scratch (not recommended, loses images/graphics).

        This is a fallback method if template approach fails.
        """
        # Create new PDF
        pdf = fitz.open()

        for page_data in doc.pages:
            # Create page with original dimensions
            page = pdf.new_page(width=page_data.width, height=page_data.height)

            # Add translated text blocks
            for block in page_data.text_blocks:
                if not block.is_translatable or not block.translated_text:
                    continue

                # Calculate shrinking
                shrinking_pct, new_font_size = (
                    self.shrinking_calculator.calculate_for_block(block)
                )
                block.shrinking_percentage = shrinking_pct
                block.final_font_size = new_font_size

                # Insert text
                self._insert_text_block(page, block)

        # Save PDF
        pdf.save(str(output_path))
        pdf.close()

        return output_path

    def _get_font_name(self, font_name: str) -> str:
        """
        Get PyMuPDF-compatible font name.

        Args:
            font_name: Original font name

        Returns:
            PyMuPDF font name
        """
        # Strip prefixes and suffixes
        clean_name = font_name.split("-")[0].split("+")[-1]

        # Map to standard fonts
        font_map = {
            "Arial": "helv",
            "Helvetica": "helv",
            "Times": "times",
            "TimesNewRoman": "times",
            "Courier": "cour",
            "CourierNew": "cour",
        }

        # Try to find match
        for key, value in font_map.items():
            if key.lower() in clean_name.lower():
                return value

        # Default
        return "helv"

    def _rgb_to_int(self, rgb: tuple) -> int:
        """
        Convert RGB tuple (0-1 range) to integer.

        Args:
            rgb: RGB tuple (r, g, b) in 0-1 range

        Returns:
            Color integer
        """
        r = int(rgb[0] * 255)
        g = int(rgb[1] * 255)
        b = int(rgb[2] * 255)

        return (r << 16) | (g << 8) | b
