"""Text fit evaluator for overflow/underflow detection."""

from typing import Dict, List

from ..models.document import Document, TextBlock
from ..utils.font_utils import estimate_text_width


class TextEvaluator:
    """Evaluate text fit within bounding boxes."""

    def __init__(self, config: dict):
        """
        Initialize text evaluator.

        Args:
            config: Evaluation configuration
        """
        self.underflow_threshold = 0.7  # Text uses < 70% of bbox
        self.overflow_tolerance = 1.05  # Allow 5% overflow

    def evaluate(self, doc: Document) -> Dict:
        """
        Evaluate text fit for document.

        Args:
            doc: Document with translated text

        Returns:
            Dict with overflow/underflow metrics
        """
        blocks = doc.all_translatable_blocks

        overflow_blocks = []
        underflow_blocks = []
        fit_ratios = []

        for block in blocks:
            if not block.translated_text or not block.final_font_size:
                continue

            # Calculate text fit ratio
            fit_ratio = self._calculate_fit_ratio(block)
            fit_ratios.append(fit_ratio)

            # Check for overflow
            if fit_ratio > self.overflow_tolerance:
                overflow_blocks.append(
                    {
                        "block_id": block.id,
                        "page": block.page_num,
                        "fit_ratio": fit_ratio,
                        "text_preview": block.translated_text[:50] + "...",
                    }
                )

            # Check for underflow
            elif fit_ratio < self.underflow_threshold:
                underflow_blocks.append(
                    {
                        "block_id": block.id,
                        "page": block.page_num,
                        "fit_ratio": fit_ratio,
                        "text_preview": block.translated_text[:50] + "...",
                    }
                )

        # Calculate metrics
        total_blocks = len(fit_ratios)
        overflow_rate = len(overflow_blocks) / total_blocks if total_blocks > 0 else 0.0
        underflow_rate = len(underflow_blocks) / total_blocks if total_blocks > 0 else 0.0
        avg_fit_ratio = sum(fit_ratios) / len(fit_ratios) if fit_ratios else 1.0

        # Calculate text fit score (0-1)
        # Ideal is fit_ratio close to 0.95 (95% of bbox used)
        ideal_fit = 0.95
        deviations = [abs(r - ideal_fit) for r in fit_ratios]
        avg_deviation = sum(deviations) / len(deviations) if deviations else 0.0
        text_fit_score = max(0.0, 1.0 - (avg_deviation * 2))  # Scale deviation to score

        return {
            "overflow_blocks": overflow_blocks,
            "underflow_blocks": underflow_blocks,
            "overflow_rate": overflow_rate,
            "underflow_rate": underflow_rate,
            "avg_fit_ratio": avg_fit_ratio,
            "text_fit_score": text_fit_score,
            "total_blocks": total_blocks,
        }

    def _calculate_fit_ratio(self, block: TextBlock) -> float:
        """
        Calculate how much of bbox is used by text.

        Args:
            block: Text block

        Returns:
            Fit ratio (1.0 = perfect fit, >1.0 = overflow, <1.0 = underflow)
        """
        bbox_width = block.bbox.x1 - block.bbox.x0

        # Estimate text width at final font size
        text_width = estimate_text_width(
            block.translated_text,
            block.font_name,
            block.final_font_size,
        )

        # Calculate ratio
        fit_ratio = text_width / bbox_width

        return fit_ratio
