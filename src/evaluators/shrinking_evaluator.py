"""Shrinking metrics evaluator for readability assessment."""

from typing import List

import numpy as np

from ..models.document import Document, TextBlock
from ..models.metrics import ShrinkingMetrics


class ShrinkingEvaluator:
    """Evaluate font shrinking and readability metrics."""

    def __init__(self, config: dict):
        """
        Initialize shrinking evaluator.

        Args:
            config: Evaluation configuration
        """
        self.minimum_font_size = config.get("reconstruction", {}).get(
            "shrinking", {}
        ).get("minimum_font_size", 8)
        self.acceptable_shrinking = config.get("reconstruction", {}).get(
            "shrinking", {}
        ).get("acceptable_shrinking_percentage", 15)
        self.warning_threshold = config.get("reconstruction", {}).get(
            "shrinking", {}
        ).get("warning_threshold", 20)

    def evaluate(self, doc: Document) -> ShrinkingMetrics:
        """
        Evaluate shrinking metrics for document.

        Args:
            doc: Document with shrinking data

        Returns:
            ShrinkingMetrics object
        """
        # Get all translatable blocks with shrinking data
        blocks = [
            b
            for b in doc.all_translatable_blocks
            if b.shrinking_percentage is not None
        ]

        if not blocks:
            # No shrinking data - perfect score
            return ShrinkingMetrics(
                avg_shrinking_pct=0.0,
                max_shrinking_pct=0.0,
                blocks_0_10_pct=0,
                blocks_10_20_pct=0,
                blocks_20_30_pct=0,
                blocks_over_30_pct=0,
                blocks_below_8pt=0,
                readability_score=1.0,
            )

        # Extract shrinking percentages
        shrinkings = [b.shrinking_percentage for b in blocks]

        # Calculate statistics
        avg_shrinking = float(np.mean(shrinkings))
        max_shrinking = float(np.max(shrinkings))

        # Count blocks by shrinking level
        blocks_0_10 = sum(1 for s in shrinkings if 0 <= s < 10)
        blocks_10_20 = sum(1 for s in shrinkings if 10 <= s < 20)
        blocks_20_30 = sum(1 for s in shrinkings if 20 <= s < 30)
        blocks_over_30 = sum(1 for s in shrinkings if s >= 30)

        # Count blocks below minimum font size
        blocks_below_8pt = sum(
            1
            for b in blocks
            if b.final_font_size and b.final_font_size < self.minimum_font_size
        )

        # Calculate readability score (0-1)
        # Weight by severity: 0-10% = excellent, 10-20% = good, 20-30% = acceptable, >30% = poor
        total_blocks = len(shrinkings)
        readability_score = (
            1.0 * blocks_0_10
            + 0.8 * blocks_10_20
            + 0.5 * blocks_20_30
            + 0.2 * blocks_over_30
        ) / total_blocks

        # Penalize blocks below minimum size
        if blocks_below_8pt > 0:
            readability_score *= 0.5  # Severe penalty

        return ShrinkingMetrics(
            avg_shrinking_pct=avg_shrinking,
            max_shrinking_pct=max_shrinking,
            blocks_0_10_pct=blocks_0_10,
            blocks_10_20_pct=blocks_10_20,
            blocks_20_30_pct=blocks_20_30,
            blocks_over_30_pct=blocks_over_30,
            blocks_below_8pt=blocks_below_8pt,
            readability_score=readability_score,
        )
