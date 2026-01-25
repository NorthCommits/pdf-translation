"""Stage 4: Comprehensive quality evaluation."""

from datetime import datetime
from pathlib import Path
from typing import Any, Dict

import numpy as np

from ..evaluators.shrinking_evaluator import ShrinkingEvaluator
from ..evaluators.structural_evaluator import StructuralEvaluator
from ..evaluators.table_evaluator import TableEvaluator
from ..evaluators.text_evaluator import TextEvaluator
from ..evaluators.visual_evaluator import VisualEvaluator
from ..models.document import Document
from ..models.metrics import EvaluationMetrics
from .base import BaseStage


class EvaluationStage(BaseStage):
    """Stage 4: Quality evaluation with multiple metrics."""

    def __init__(self, config: Dict[str, Any], storage: Any):
        """Initialize evaluation stage."""
        super().__init__(config, storage)

        # Initialize evaluators
        self.visual_evaluator = VisualEvaluator(config.get("evaluation", {}))
        self.shrinking_evaluator = ShrinkingEvaluator(config)
        self.text_evaluator = TextEvaluator(config.get("evaluation", {}))
        self.table_evaluator = TableEvaluator(config.get("evaluation", {}))
        self.structural_evaluator = StructuralEvaluator(config.get("evaluation", {}))

        # Get scoring weights
        weights = config.get("evaluation", {}).get("scoring_weights", {})
        self.weights = {
            "ssim": weights.get("ssim", 0.25),
            "readability": weights.get("readability", 0.20),
            "shrinking": weights.get("shrinking", 0.15),
            "table": weights.get("table", 0.12),
            "overflow": weights.get("overflow", 0.10),
            "bbox_coverage": weights.get("bbox_coverage", 0.08),
            "spacing": weights.get("spacing", 0.07),
            "expansion_accuracy": weights.get("expansion_accuracy", 0.03),
        }

    async def execute(
        self,
        doc: Document,
        original_pdf_path: Path,
        translated_pdf_path: Path,
        iteration: int = 0,
    ) -> EvaluationMetrics:
        """
        Evaluate translated PDF quality.

        Args:
            doc: Document with translation data
            original_pdf_path: Path to original PDF
            translated_pdf_path: Path to translated PDF
            iteration: Current iteration number

        Returns:
            EvaluationMetrics object
        """
        self.logger.info(f"Evaluating translation quality for iteration {iteration}")

        # 1. Visual similarity (SSIM)
        self.logger.info("  Computing visual similarity (SSIM)...")
        visual_metrics = self.visual_evaluator.evaluate(
            original_pdf_path, translated_pdf_path
        )
        ssim_score = visual_metrics["ssim_score"]

        # 2. Shrinking metrics (readability)
        self.logger.info("  Analyzing font shrinking...")
        shrinking_metrics = self.shrinking_evaluator.evaluate(doc)

        # 3. Text fit (overflow/underflow)
        self.logger.info("  Checking text fit...")
        text_metrics = self.text_evaluator.evaluate(doc)

        # 4. Table alignment
        self.logger.info("  Evaluating table alignment...")
        table_metrics = self.table_evaluator.evaluate(doc)

        # 5. Structural consistency
        self.logger.info("  Assessing structural consistency...")
        structural_metrics = self.structural_evaluator.evaluate(doc)

        # 6. Language expansion accuracy
        expansion_accuracy = self._calculate_expansion_accuracy(doc)

        # Calculate composite score
        composite_score = self._calculate_composite_score(
            ssim_score,
            shrinking_metrics.readability_score,
            shrinking_metrics.avg_shrinking_pct,
            table_metrics["table_alignment_score"],
            text_metrics["overflow_rate"],
            structural_metrics["bbox_coverage"],
            structural_metrics["spacing_score"],
            expansion_accuracy,
        )

        # Calculate language expansion ratios
        actual_expansion_ratio = self._calculate_actual_expansion(doc)
        expected_expansion_ratio = (
            doc.all_translatable_blocks[0].expected_expansion_ratio
            if doc.all_translatable_blocks
            and doc.all_translatable_blocks[0].expected_expansion_ratio
            else 1.0
        )

        # Calculate average length ratio
        avg_length_ratio = 0.0
        if doc.all_translatable_blocks:
            ratios = [
                len(b.translated_text) / len(b.text)
                for b in doc.all_translatable_blocks
                if b.translated_text and b.text
            ]
            avg_length_ratio = float(np.mean(ratios)) if ratios else 1.0

        # Create metrics object
        metrics = EvaluationMetrics(
            job_id=doc.id,
            iteration=iteration,
            timestamp=datetime.now(),
            ssim_score=ssim_score,
            pixel_diff_percentage=0.0,  # Not calculated yet
            overflow_blocks=len(text_metrics["overflow_blocks"]),
            underflow_blocks=len(text_metrics["underflow_blocks"]),
            total_blocks=text_metrics["total_blocks"],
            avg_length_ratio=avg_length_ratio,
            shrinking=shrinking_metrics,
            bbox_coverage_ratio=structural_metrics["bbox_coverage"],
            spacing_deviation=1.0 - structural_metrics["spacing_score"],
            table_alignment_score=table_metrics["table_alignment_score"],
            table_structure_preserved=table_metrics["table_alignment_score"] > 0.8,
            expected_expansion_ratio=expected_expansion_ratio,
            actual_expansion_ratio=actual_expansion_ratio,
            expansion_accuracy=expansion_accuracy,
            composite_score=composite_score,
        )

        # Save to database
        self.storage.save_metrics(metrics)

        # Log summary
        self._log_evaluation_summary(metrics)

        # Save checkpoint
        self.save_checkpoint(
            doc.id,
            {
                "iteration": iteration,
                "composite_score": composite_score,
                "ssim_score": ssim_score,
                "readability_score": shrinking_metrics.readability_score,
            },
        )

        return metrics

    def _calculate_composite_score(
        self,
        ssim: float,
        readability: float,
        avg_shrinking_pct: float,
        table_score: float,
        overflow_rate: float,
        bbox_coverage: float,
        spacing_score: float,
        expansion_accuracy: float,
    ) -> float:
        """
        Calculate weighted composite score.

        Args:
            ssim: SSIM score (0-1)
            readability: Readability score (0-1)
            avg_shrinking_pct: Average shrinking percentage (0-100)
            table_score: Table alignment score (0-1)
            overflow_rate: Overflow rate (0-1)
            bbox_coverage: Bbox coverage score (0-1)
            spacing_score: Spacing score (0-1)
            expansion_accuracy: Expansion accuracy (0-1)

        Returns:
            Composite score (0-1)
        """
        # Normalize shrinking to 0-1 score (0% = 1.0, 30% = 0.0)
        shrinking_score = max(0.0, 1.0 - (avg_shrinking_pct / 30))

        # Normalize overflow to 0-1 score (0% = 1.0, 100% = 0.0)
        overflow_score = 1.0 - overflow_rate

        # Calculate weighted sum
        score = (
            self.weights["ssim"] * ssim
            + self.weights["readability"] * readability
            + self.weights["shrinking"] * shrinking_score
            + self.weights["table"] * table_score
            + self.weights["overflow"] * overflow_score
            + self.weights["bbox_coverage"] * bbox_coverage
            + self.weights["spacing"] * spacing_score
            + self.weights["expansion_accuracy"] * expansion_accuracy
        )

        return score

    def _calculate_actual_expansion(self, doc: Document) -> float:
        """
        Calculate actual expansion ratio from translations.

        Args:
            doc: Document with translation data

        Returns:
            Actual expansion ratio
        """
        blocks = doc.all_translatable_blocks

        if not blocks:
            return 1.0

        ratios = []
        for block in blocks:
            if not block.translated_text or not block.text:
                continue

            ratio = len(block.translated_text) / len(block.text)
            ratios.append(ratio)

        if not ratios:
            return 1.0

        return float(np.mean(ratios))

    def _calculate_expansion_accuracy(self, doc: Document) -> float:
        """
        Calculate how accurately we predicted language expansion.

        Args:
            doc: Document with translation data

        Returns:
            Accuracy score (0-1)
        """
        blocks = doc.all_translatable_blocks

        if not blocks:
            return 1.0

        # Calculate actual vs expected expansion
        deviations = []
        for block in blocks:
            if not block.translated_text or not block.expected_expansion_ratio:
                continue

            actual_ratio = len(block.translated_text) / len(block.text)
            expected_ratio = block.expected_expansion_ratio

            # Calculate deviation
            deviation = abs(actual_ratio - expected_ratio) / expected_ratio
            deviations.append(deviation)

        if not deviations:
            return 1.0

        # Average deviation
        avg_deviation = sum(deviations) / len(deviations)

        # Convert to score (0% deviation = 1.0, 50%+ deviation = 0.0)
        accuracy = max(0.0, 1.0 - (avg_deviation * 2))

        return accuracy

    def _log_evaluation_summary(self, metrics: EvaluationMetrics) -> None:
        """Log evaluation summary."""
        self.logger.info(f"\n{'='*80}")
        self.logger.info(f"EVALUATION RESULTS - Iteration {metrics.iteration}")
        self.logger.info(f"{'='*80}")
        self.logger.info(f"Composite Score: {metrics.composite_score:.3f}")
        self.logger.info(f"\nComponent Scores:")
        self.logger.info(f"  SSIM (visual similarity): {metrics.ssim_score:.3f}")
        self.logger.info(
            f"  Readability: {metrics.shrinking.readability_score:.3f}"
        )
        self.logger.info(
            f"  Avg Shrinking: {metrics.shrinking.avg_shrinking_pct:.1f}%"
        )
        self.logger.info(
            f"  Table Alignment: {metrics.table_alignment_score:.3f}"
        )
        self.logger.info(f"  Overflow Rate: {metrics.overflow_rate:.1%}")
        self.logger.info(f"  Bbox Coverage: {metrics.bbox_coverage_ratio:.3f}")
        self.logger.info(f"  Spacing: {1.0 - metrics.spacing_deviation:.3f}")
        self.logger.info(f"  Expansion Accuracy: {metrics.expansion_accuracy:.3f}")

        # Shrinking breakdown
        sm = metrics.shrinking
        self.logger.info(f"\nShrinking Breakdown:")
        self.logger.info(
            f"  0-10%: {sm.blocks_0_10_pct} blocks (excellent)"
        )
        self.logger.info(
            f"  10-20%: {sm.blocks_10_20_pct} blocks (good)"
        )
        self.logger.info(
            f"  20-30%: {sm.blocks_20_30_pct} blocks (acceptable)"
        )
        self.logger.info(
            f"  >30%: {sm.blocks_over_30_pct} blocks (poor)"
        )
        if sm.blocks_below_8pt > 0:
            self.logger.warning(
                f"  WARNING: {sm.blocks_below_8pt} blocks below 8pt minimum!"
            )

        self.logger.info(f"{'='*80}\n")

    def validate_input(self, doc: Document) -> bool:
        """Validate document has required data."""
        if not doc.all_translatable_blocks:
            self.logger.error("Document has no translatable blocks")
            return False

        return True
