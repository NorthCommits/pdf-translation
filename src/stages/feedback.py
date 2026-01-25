"""Stage 5: Feedback loop with shrinking optimization."""

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional

from ..models.document import Document
from ..models.metrics import EvaluationMetrics
from .base import BaseStage


@dataclass
class Adjustment:
    """Represents a specific adjustment to apply."""

    type: str  # "prompt", "config", "selective_retranslation"
    action: str  # Description of what to do
    target: Optional[str] = None  # Target path/block
    new_value: Optional[Any] = None  # New value to apply


@dataclass
class FeedbackDecision:
    """Decision whether to continue refinement and what adjustments to make."""

    continue_refinement: bool
    reason: str
    adjustments: List[Adjustment]
    priority: str  # "critical", "high", "medium", "low"


class FeedbackStage(BaseStage):
    """Stage 5: Feedback loop for iterative refinement."""

    def __init__(self, config: Dict[str, Any], storage: Any):
        """Initialize feedback stage."""
        super().__init__(config, storage)

        # Get feedback configuration
        feedback_config = config.get("feedback", {})
        self.max_iterations = feedback_config.get("max_iterations", 3)
        self.quality_threshold = feedback_config.get("quality_threshold", 0.96)

        # Get shrinking thresholds
        shrinking_config = config.get("reconstruction", {}).get("shrinking", {})
        self.acceptable_shrinking = shrinking_config.get(
            "acceptable_shrinking_percentage", 15
        )
        self.warning_threshold = shrinking_config.get("warning_threshold", 20)
        self.minimum_font_size = shrinking_config.get("minimum_font_size", 8)

    async def execute(
        self,
        metrics: EvaluationMetrics,
        doc: Document,
        iteration: int,
    ) -> FeedbackDecision:
        """
        Analyze metrics and decide on next steps.

        Args:
            metrics: Evaluation metrics from current iteration
            doc: Document with current translation
            iteration: Current iteration number

        Returns:
            FeedbackDecision with adjustments
        """
        self.logger.info(f"Analyzing feedback for iteration {iteration}")

        # Make decision
        decision = self._make_decision(metrics, iteration)

        # Log decision
        self._log_decision(decision, metrics)

        # Save checkpoint
        self.save_checkpoint(
            doc.id,
            {
                "iteration": iteration,
                "decision": decision.reason,
                "continue": decision.continue_refinement,
                "priority": decision.priority,
                "num_adjustments": len(decision.adjustments),
            },
        )

        return decision

    def _make_decision(
        self, metrics: EvaluationMetrics, iteration: int
    ) -> FeedbackDecision:
        """
        Make feedback decision based on metrics.

        Priority order:
        1. Critical readability issues (blocks below 8pt)
        2. Quality threshold met
        3. Iteration limit reached
        4. Excessive shrinking
        5. Other issues
        """
        # Priority 1: Critical readability
        if metrics.shrinking.blocks_below_8pt > 0:
            return self._handle_critical_readability(metrics, iteration)

        # Priority 2: Quality threshold met
        if metrics.composite_score >= self.quality_threshold:
            return FeedbackDecision(
                continue_refinement=False,
                reason=f"Quality threshold met: {metrics.composite_score:.3f} >= {self.quality_threshold}",
                adjustments=[],
                priority="low",
            )

        # Priority 3: Iteration limit
        if iteration >= self.max_iterations:
            return FeedbackDecision(
                continue_refinement=False,
                reason=f"Max iterations reached ({self.max_iterations})",
                adjustments=[],
                priority="low",
            )

        # Priority 4: Excessive shrinking
        if metrics.shrinking.avg_shrinking_pct > self.warning_threshold:
            return self._handle_excessive_shrinking(metrics, iteration)

        # Priority 5: Other issues
        return self._handle_standard_refinement(metrics, iteration)

    def _handle_critical_readability(
        self, metrics: EvaluationMetrics, iteration: int
    ) -> FeedbackDecision:
        """Handle blocks below minimum font size."""
        adjustments = []

        # Use ultra-concise prompt
        adjustments.append(
            Adjustment(
                type="prompt",
                action="level_4_critical",
                target="conciseness_level",
            )
        )

        # Reduce length multiplier aggressively
        adjustments.append(
            Adjustment(
                type="config",
                action="reduce_length_multiplier",
                target="translation.length_constraints.base_multiplier",
                new_value=0.75,  # 25% reduction
            )
        )

        # Mark blocks for selective retranslation
        adjustments.append(
            Adjustment(
                type="selective_retranslation",
                action="retranslate_problematic_blocks",
                target="blocks_below_8pt",
            )
        )

        return FeedbackDecision(
            continue_refinement=iteration < self.max_iterations,
            reason=f"CRITICAL: {metrics.shrinking.blocks_below_8pt} blocks below {self.minimum_font_size}pt",
            adjustments=adjustments,
            priority="critical",
        )

    def _handle_excessive_shrinking(
        self, metrics: EvaluationMetrics, iteration: int
    ) -> FeedbackDecision:
        """Handle high average shrinking."""
        adjustments = []

        avg_shrinking = metrics.shrinking.avg_shrinking_pct

        # Determine conciseness level
        if avg_shrinking > 30:
            level = "level_4_critical"
            multiplier = 0.75
        elif avg_shrinking > 25:
            level = "level_3_aggressive"
            multiplier = 0.85
        elif avg_shrinking > 20:
            level = "level_2_moderate"
            multiplier = 0.90
        else:
            level = "level_1_minor"
            multiplier = 0.95

        adjustments.append(
            Adjustment(
                type="prompt",
                action=level,
                target="conciseness_level",
            )
        )

        adjustments.append(
            Adjustment(
                type="config",
                action="reduce_length_multiplier",
                target="translation.length_constraints.base_multiplier",
                new_value=multiplier,
            )
        )

        # If many blocks need high shrinking, adjust expansion ratio
        if metrics.shrinking.blocks_over_30_pct > 0:
            adjustments.append(
                Adjustment(
                    type="config",
                    action="adjust_expansion_ratio",
                    target="language_expansion_ratio",
                    new_value=metrics.actual_expansion_ratio,  # Use actual observed
                )
            )

        return FeedbackDecision(
            continue_refinement=True,
            reason=f"Excessive shrinking: avg={avg_shrinking:.1f}%, {metrics.shrinking.blocks_over_30_pct} blocks >30%",
            adjustments=adjustments,
            priority="high",
        )

    def _handle_standard_refinement(
        self, metrics: EvaluationMetrics, iteration: int
    ) -> FeedbackDecision:
        """Handle standard refinement cases."""
        adjustments = []
        issues = []

        # Check overflow
        if metrics.overflow_rate > 0.1:
            issues.append(f"overflow_rate={metrics.overflow_rate:.1%}")
            adjustments.append(
                Adjustment(
                    type="prompt",
                    action="level_2_moderate",
                    target="conciseness_level",
                )
            )
            adjustments.append(
                Adjustment(
                    type="config",
                    action="reduce_length_multiplier",
                    target="translation.length_constraints.base_multiplier",
                    new_value=0.92,
                )
            )

        # Check table issues
        if metrics.table_alignment_score < 0.8:
            issues.append(f"table_score={metrics.table_alignment_score:.3f}")
            adjustments.append(
                Adjustment(
                    type="prompt",
                    action="enable_table_mode",
                    target="translation_mode",
                )
            )

        # Check if translations are too short (underutilizing space)
        if metrics.shrinking.avg_shrinking_pct < 5:
            issues.append("underutilizing_space")
            adjustments.append(
                Adjustment(
                    type="prompt",
                    action="allow_natural_phrasing",
                    target="conciseness_level",
                )
            )
            adjustments.append(
                Adjustment(
                    type="config",
                    action="increase_length_multiplier",
                    target="translation.length_constraints.base_multiplier",
                    new_value=1.05,
                )
            )

        # Check expansion accuracy
        if metrics.expansion_accuracy < 0.7:
            issues.append(f"expansion_accuracy={metrics.expansion_accuracy:.3f}")
            adjustments.append(
                Adjustment(
                    type="config",
                    action="update_expansion_ratio",
                    target="language_expansion_ratio",
                    new_value=metrics.actual_expansion_ratio,
                )
            )

        if not adjustments:
            # Score below threshold but no specific issues identified
            adjustments.append(
                Adjustment(
                    type="prompt",
                    action="level_1_minor",
                    target="conciseness_level",
                )
            )
            issues.append("general_quality_improvement")

        return FeedbackDecision(
            continue_refinement=True,
            reason=f"Standard refinement: {', '.join(issues)}",
            adjustments=adjustments,
            priority="medium",
        )

    def _log_decision(
        self, decision: FeedbackDecision, metrics: EvaluationMetrics
    ) -> None:
        """Log feedback decision."""
        self.logger.info(f"\n{'='*80}")
        self.logger.info(f"FEEDBACK DECISION - Priority: {decision.priority.upper()}")
        self.logger.info(f"{'='*80}")
        self.logger.info(f"Continue: {decision.continue_refinement}")
        self.logger.info(f"Reason: {decision.reason}")

        if decision.adjustments:
            self.logger.info(f"\nAdjustments ({len(decision.adjustments)}):")
            for i, adj in enumerate(decision.adjustments, 1):
                self.logger.info(f"  {i}. [{adj.type}] {adj.action}")
                if adj.target:
                    self.logger.info(f"     Target: {adj.target}")
                if adj.new_value is not None:
                    self.logger.info(f"     Value: {adj.new_value}")

        self.logger.info(f"{'='*80}\n")

    def validate_input(self, metrics: EvaluationMetrics) -> bool:
        """Validate metrics have required data."""
        if metrics.composite_score is None:
            self.logger.error("Metrics missing composite score")
            return False

        return True
