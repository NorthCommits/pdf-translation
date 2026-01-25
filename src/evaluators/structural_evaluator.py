"""Structural evaluator for spacing and bbox coverage."""

from typing import Dict

import numpy as np

from ..models.document import Document


class StructuralEvaluator:
    """Evaluate structural preservation of layout."""

    def __init__(self, config: dict):
        """
        Initialize structural evaluator.

        Args:
            config: Evaluation configuration
        """
        pass  # No config needed for now

    def evaluate(self, doc: Document) -> Dict:
        """
        Evaluate structural metrics for document.

        Args:
            doc: Document

        Returns:
            Dict with structural metrics
        """
        # Calculate bbox coverage (how efficiently text uses space)
        bbox_coverage = self._calculate_bbox_coverage(doc)

        # Calculate spacing consistency
        spacing_score = self._calculate_spacing_consistency(doc)

        # Overall structural score
        structural_score = (bbox_coverage + spacing_score) / 2

        return {
            "bbox_coverage": bbox_coverage,
            "spacing_score": spacing_score,
            "structural_score": structural_score,
        }

    def _calculate_bbox_coverage(self, doc: Document) -> float:
        """
        Calculate how efficiently text uses bounding boxes.

        Args:
            doc: Document

        Returns:
            Coverage score (0-1)
        """
        blocks = doc.all_translatable_blocks

        if not blocks:
            return 1.0

        # Ideal coverage is ~0.9 (90% of bbox used)
        ideal_coverage = 0.9
        coverages = []

        for block in blocks:
            if not block.final_font_size or not block.shrinking_percentage:
                continue

            # Coverage = 1 - (shrinking / 100)
            # If shrinking is 10%, coverage is 0.9
            coverage = 1.0 - (block.shrinking_percentage / 100)
            coverages.append(coverage)

        if not coverages:
            return 1.0

        avg_coverage = float(np.mean(coverages))

        # Score based on deviation from ideal
        deviation = abs(avg_coverage - ideal_coverage)
        score = max(0.0, 1.0 - (deviation * 2))  # Scale deviation

        return score

    def _calculate_spacing_consistency(self, doc: Document) -> float:
        """
        Calculate consistency of spacing between blocks.

        Args:
            doc: Document

        Returns:
            Spacing score (0-1)
        """
        # Calculate vertical spacing between consecutive blocks on each page
        all_spacings = []

        for page in doc.pages:
            blocks = sorted(
                [b for b in page.text_blocks if b.is_translatable],
                key=lambda b: (b.bbox.y0, b.bbox.x0),
            )

            if len(blocks) < 2:
                continue

            # Calculate vertical gaps
            for i in range(len(blocks) - 1):
                current_block = blocks[i]
                next_block = blocks[i + 1]

                # Vertical gap
                gap = next_block.bbox.y0 - current_block.bbox.y1

                if gap > 0:  # Only consider positive gaps
                    all_spacings.append(gap)

        if not all_spacings:
            return 1.0

        # Calculate consistency (lower std deviation = more consistent)
        std_dev = float(np.std(all_spacings))

        # Score: lower deviation = higher score
        # 0 deviation = 1.0 score
        # 20+ pixels deviation = 0.0 score
        score = max(0.0, 1.0 - (std_dev / 20.0))

        return score
