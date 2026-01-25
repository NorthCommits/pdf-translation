"""Calculator for minimum font shrinking needed to fit text."""

from typing import Tuple

from ..models.document import BoundingBox, TextBlock
from ..utils.font_utils import estimate_text_width


class ShrinkingCalculator:
    """Calculates minimum font shrinking needed to fit text in bounding box."""

    def __init__(self, config: dict):
        """
        Initialize shrinking calculator.

        Args:
            config: Shrinking configuration
        """
        self.config = config
        self.minimum_font_size = config.get("minimum_font_size", 8.0)
        self.maximum_shrinking_pct = config.get("maximum_shrinking_percentage", 30.0)

    def calculate_minimum_shrinking(
        self,
        text: str,
        bbox: BoundingBox,
        font_name: str,
        original_font_size: float,
    ) -> Tuple[float, float]:
        """
        Calculate minimum shrinking percentage and resulting font size.

        Args:
            text: Text to fit
            bbox: Bounding box to fit text in
            font_name: Font name
            original_font_size: Original font size in points

        Returns:
            Tuple of (shrinking_percentage, new_font_size)
            shrinking_percentage: 0-100, where 0 = no shrink, 30 = 30% smaller
            new_font_size: Final font size to use
        """
        bbox_width = bbox.x1 - bbox.x0
        bbox_height = bbox.y1 - bbox.y0

        # Calculate text dimensions at original size
        text_width = estimate_text_width(text, font_name, original_font_size)
        text_height = original_font_size * 1.2  # Line height

        # Calculate required scaling factors
        width_scale = bbox_width / text_width if text_width > bbox_width else 1.0
        height_scale = bbox_height / text_height if text_height > bbox_height else 1.0

        # Use minimum (most restrictive), never enlarge
        scale_factor = min(width_scale, height_scale, 1.0)

        # Calculate new font size
        new_font_size = original_font_size * scale_factor

        # Enforce minimum
        if new_font_size < self.minimum_font_size:
            new_font_size = self.minimum_font_size
            scale_factor = self.minimum_font_size / original_font_size

        # Calculate shrinking percentage
        shrinking_pct = (1 - scale_factor) * 100

        return shrinking_pct, new_font_size

    def calculate_for_block(self, block: TextBlock) -> Tuple[float, float]:
        """
        Calculate shrinking for a text block.

        Args:
            block: Text block with translated text

        Returns:
            Tuple of (shrinking_percentage, new_font_size)
        """
        if not block.translated_text:
            return 0.0, block.font_size

        return self.calculate_minimum_shrinking(
            block.translated_text,
            block.bbox,
            block.font_name,
            block.font_size,
        )

    def needs_shrinking(self, shrinking_pct: float) -> bool:
        """
        Check if shrinking percentage is significant.

        Args:
            shrinking_pct: Shrinking percentage

        Returns:
            True if shrinking is needed
        """
        return shrinking_pct > 1.0  # More than 1% shrink

    def is_acceptable(self, shrinking_pct: float) -> bool:
        """
        Check if shrinking percentage is acceptable.

        Args:
            shrinking_pct: Shrinking percentage

        Returns:
            True if within acceptable range
        """
        return shrinking_pct <= self.config.get("acceptable_shrinking_percentage", 15.0)

    def is_excessive(self, shrinking_pct: float) -> bool:
        """
        Check if shrinking percentage is excessive.

        Args:
            shrinking_pct: Shrinking percentage

        Returns:
            True if exceeds warning threshold
        """
        return shrinking_pct > self.config.get("warning_threshold", 20.0)

    def is_critical(self, shrinking_pct: float, font_size: float) -> bool:
        """
        Check if shrinking is critical (readability concern).

        Args:
            shrinking_pct: Shrinking percentage
            font_size: Final font size

        Returns:
            True if critical
        """
        return (
            shrinking_pct > self.maximum_shrinking_pct
            or font_size < self.minimum_font_size
        )
