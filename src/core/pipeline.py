"""Translation pipeline orchestrator with feedback loop."""

import logging
from pathlib import Path
from typing import Any, Dict, Optional

from ..models.document import Document
from ..models.metrics import EvaluationMetrics
from ..stages.adjustment_applier import AdjustmentApplier
from ..stages.evaluation import EvaluationStage
from ..stages.extraction import ExtractionStage
from ..stages.feedback import FeedbackDecision, FeedbackStage
from ..stages.reconstruction import ReconstructionStage
from ..stages.translation import TranslationStage
from ..storage.database import Storage


class TranslationPipeline:
    """
    Orchestrates the 5-stage translation pipeline with feedback loop.

    Stages:
    1. Extraction (layout-aware)
    2. Translation (language-aware constraints)
    3. Reconstruction (template-based with minimum shrinking)
    4. Evaluation (comprehensive quality assessment)
    5. Feedback (shrinking optimization)

    The feedback loop iteratively refines translation based on evaluation metrics.
    """

    def __init__(self, config: Dict[str, Any], storage: Storage):
        """
        Initialize translation pipeline.

        Args:
            config: Full pipeline configuration
            storage: Storage manager
        """
        self.config = config
        self.storage = storage
        self.logger = logging.getLogger(__name__)

        # Initialize stages
        self.extraction_stage = ExtractionStage(
            config.get("extraction", {}), storage
        )
        self.translation_stage = TranslationStage(
            config.get("translation", {}), storage
        )
        self.reconstruction_stage = ReconstructionStage(
            config.get("reconstruction", {}), storage
        )
        self.evaluation_stage = EvaluationStage(config, storage)
        self.feedback_stage = FeedbackStage(config, storage)

        # Feedback loop settings
        feedback_config = config.get("feedback", {})
        self.feedback_enabled = feedback_config.get("enabled", True)
        self.max_iterations = feedback_config.get("max_iterations", 3)
        self.quality_threshold = feedback_config.get("quality_threshold", 0.96)

        # Adjustment applier
        self.adjustment_applier = AdjustmentApplier(config)

    async def translate(
        self,
        pdf_path: Path,
        target_language: str,
        source_language: str = "en",
    ) -> Dict[str, Any]:
        """
        Translate PDF with feedback loop.

        Args:
            pdf_path: Path to input PDF
            target_language: Target language code
            source_language: Source language code

        Returns:
            Dict with final_pdf_path, metrics, job_id
        """
        self.logger.info(f"\n{'='*80}")
        self.logger.info(f"STARTING TRANSLATION PIPELINE")
        self.logger.info(f"{'='*80}")
        self.logger.info(f"Input: {pdf_path.name}")
        self.logger.info(f"Translation: {source_language} → {target_language}")
        self.logger.info(f"Feedback loop: {'enabled' if self.feedback_enabled else 'disabled'}")
        self.logger.info(f"{'='*80}\n")

        # Stage 1: Extract
        doc = await self._stage_1_extract(pdf_path, source_language, target_language)

        # Feedback loop
        iteration = 0
        final_pdf_path = None
        final_metrics = None

        while iteration < self.max_iterations:
            self.logger.info(f"\n{'='*80}")
            self.logger.info(f"ITERATION {iteration}")
            self.logger.info(f"{'='*80}\n")

            # Stage 2: Translate
            doc = await self._stage_2_translate(doc, iteration)

            # Stage 3: Reconstruct
            output_pdf = await self._stage_3_reconstruct(doc, pdf_path, iteration)
            final_pdf_path = output_pdf

            # Stage 4: Evaluate
            metrics = await self._stage_4_evaluate(
                doc, pdf_path, output_pdf, iteration
            )
            final_metrics = metrics

            # Stage 5: Feedback (if enabled)
            if not self.feedback_enabled:
                self.logger.info("Feedback loop disabled - stopping")
                break

            decision = await self._stage_5_feedback(metrics, doc, iteration)

            # Check if we should continue
            if not decision.continue_refinement:
                self.logger.info(f"Stopping: {decision.reason}")
                break

            # Apply adjustments for next iteration
            self._apply_adjustments(decision, doc)

            iteration += 1

        # Final summary
        self._log_final_summary(doc, final_metrics, iteration)

        return {
            "job_id": doc.id,
            "final_pdf_path": final_pdf_path,
            "final_metrics": final_metrics,
            "total_iterations": iteration + 1,
            "composite_score": final_metrics.composite_score if final_metrics else None,
        }

    async def _stage_1_extract(
        self, pdf_path: Path, source_lang: str, target_lang: str
    ) -> Document:
        """Execute Stage 1: Extraction."""
        self.logger.info("[Stage 1: Extraction]")
        doc = await self.extraction_stage.execute(pdf_path)

        # Set language metadata
        doc.language_source = source_lang
        doc.language_target = target_lang

        self.logger.info(
            f"✓ Extracted {len(doc.all_translatable_blocks)} translatable blocks"
        )

        return doc

    async def _stage_2_translate(self, doc: Document, iteration: int) -> Document:
        """Execute Stage 2: Translation."""
        self.logger.info("[Stage 2: Translation]")
        doc = await self.translation_stage.execute(doc, iteration=iteration)

        self.logger.info(
            f"✓ Translated {len(doc.all_translatable_blocks)} blocks"
        )

        return doc

    async def _stage_3_reconstruct(
        self, doc: Document, original_pdf_path: Path, iteration: int
    ) -> Path:
        """Execute Stage 3: Reconstruction."""
        self.logger.info("[Stage 3: Reconstruction]")
        output_pdf = await self.reconstruction_stage.execute(
            doc, original_pdf_path, iteration=iteration
        )

        self.logger.info(f"✓ Generated PDF: {output_pdf}")

        return output_pdf

    async def _stage_4_evaluate(
        self,
        doc: Document,
        original_pdf_path: Path,
        translated_pdf_path: Path,
        iteration: int,
    ) -> EvaluationMetrics:
        """Execute Stage 4: Evaluation."""
        self.logger.info("[Stage 4: Evaluation]")
        metrics = await self.evaluation_stage.execute(
            doc, original_pdf_path, translated_pdf_path, iteration=iteration
        )

        self.logger.info(f"✓ Composite Score: {metrics.composite_score:.3f}")

        return metrics

    async def _stage_5_feedback(
        self, metrics: EvaluationMetrics, doc: Document, iteration: int
    ) -> FeedbackDecision:
        """Execute Stage 5: Feedback."""
        self.logger.info("[Stage 5: Feedback]")
        decision = await self.feedback_stage.execute(metrics, doc, iteration)

        return decision

    def _apply_adjustments(self, decision: FeedbackDecision, doc: Document) -> None:
        """Apply feedback adjustments to configuration."""
        if not decision.adjustments:
            return

        self.logger.info(f"\n{'='*80}")
        self.logger.info("APPLYING ADJUSTMENTS FOR NEXT ITERATION")
        self.logger.info(f"{'='*80}\n")

        # Apply adjustments to translation config
        translation_config = self.config.get("translation", {})
        new_config = self.adjustment_applier.apply_adjustments(
            decision.adjustments, {"translation": translation_config}
        )

        # Update translation stage config
        if "translation" in new_config:
            self.translation_stage.config = new_config["translation"]

        # Log applied adjustments
        summary = self.adjustment_applier.get_applied_summary()
        self.logger.info(f"Applied adjustments:\n{summary}\n")

    def _log_final_summary(
        self, doc: Document, metrics: Optional[EvaluationMetrics], iterations: int
    ) -> None:
        """Log final pipeline summary."""
        self.logger.info(f"\n{'='*80}")
        self.logger.info("TRANSLATION PIPELINE COMPLETE")
        self.logger.info(f"{'='*80}")
        self.logger.info(f"Total iterations: {iterations + 1}")

        if metrics:
            self.logger.info(f"Final composite score: {metrics.composite_score:.3f}")
            self.logger.info(f"Final readability: {metrics.shrinking.readability_score:.3f}")
            self.logger.info(f"Final avg shrinking: {metrics.shrinking.avg_shrinking_pct:.1f}%")

            # Quality assessment
            if metrics.composite_score >= self.quality_threshold:
                self.logger.info(f"\n✅ QUALITY TARGET ACHIEVED ({self.quality_threshold})")
            else:
                self.logger.info(f"\n⚠️  Quality below target ({self.quality_threshold})")

        self.logger.info(f"{'='*80}\n")
