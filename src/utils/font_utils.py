"""Font utilities for text dimension calculations."""

from typing import Dict

from ..models.document import BoundingBox, TextBlock


# Average character width ratios for common fonts (as fraction of font size)
FONT_WIDTH_RATIOS = {
    "Arial": 0.52,
    "Helvetica": 0.52,
    "Times": 0.45,
    "Times New Roman": 0.45,
    "Courier": 0.60,  # Monospace
    "Verdana": 0.58,
    "Georgia": 0.50,
    "default": 0.52,  # Default ratio
}


def get_avg_char_width(font_name: str, font_size: float) -> float:
    """
    Get average character width for a font.

    Args:
        font_name: Font name
        font_size: Font size in points

    Returns:
        Average character width in points
    """
    # Normalize font name
    font_key = font_name.split("-")[0].split("+")[-1]  # Remove prefixes

    # Get ratio for this font
    ratio = FONT_WIDTH_RATIOS.get(font_key, FONT_WIDTH_RATIOS["default"])

    return font_size * ratio


def estimate_text_width(
    text: str, font_name: str, font_size: float
) -> float:
    """
    Estimate text width in points.

    Args:
        text: Text to measure
        font_name: Font name
        font_size: Font size in points

    Returns:
        Estimated width in points
    """
    avg_char_width = get_avg_char_width(font_name, font_size)
    return len(text) * avg_char_width


def calculate_max_chars(
    bbox: BoundingBox,
    font_name: str,
    font_size: float,
    expansion_ratio: float = 1.0,
) -> int:
    """
    Calculate maximum characters that fit in bounding box.

    Args:
        bbox: Bounding box
        font_name: Font name
        font_size: Font size in points
        expansion_ratio: Language expansion ratio (e.g., 1.25 for Spanish)

    Returns:
        Maximum number of characters
    """
    bbox_width = bbox.x1 - bbox.x0
    bbox_height = bbox.y1 - bbox.y0

    # Calculate characters per line
    avg_char_width = get_avg_char_width(font_name, font_size)
    chars_per_line = bbox_width / avg_char_width

    # Calculate number of lines
    line_height = font_size * 1.2  # Typical line spacing
    num_lines = bbox_height / line_height

    # Total characters
    base_max_chars = int(chars_per_line * num_lines)

    # Adjust for language expansion
    # If Spanish is 25% longer (ratio=1.25), we need to reduce max_chars by 20%
    adjusted_max = base_max_chars / expansion_ratio

    # Apply safety margin (95% of calculated)
    safe_max = int(adjusted_max * 0.95)

    return max(1, safe_max)  # At least 1 character


def calculate_min_chars(
    bbox: BoundingBox,
    font_name: str,
    font_size: float,
) -> int:
    """
    Calculate minimum characters for reasonable text density.

    Args:
        bbox: Bounding box
        font_name: Font name
        font_size: Font size in points

    Returns:
        Minimum number of characters
    """
    # Minimum is ~70% of max (without expansion ratio)
    max_chars = calculate_max_chars(bbox, font_name, font_size, expansion_ratio=1.0)
    return int(max_chars * 0.7)


def calculate_text_dimensions(
    text: str,
    font_name: str,
    font_size: float,
) -> Dict[str, float]:
    """
    Calculate text dimensions.

    Args:
        text: Text to measure
        font_name: Font name
        font_size: Font size in points

    Returns:
        Dict with 'width' and 'height' in points
    """
    # Estimate width
    width = estimate_text_width(text, font_name, font_size)

    # Estimate height (single line)
    height = font_size * 1.2

    return {"width": width, "height": height}
