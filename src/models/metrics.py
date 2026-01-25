"""Evaluation metrics data models."""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Optional


@dataclass
class ShrinkingMetrics:
    """Font shrinking metrics for readability assessment."""
    avg_shrinking_pct: float
    max_shrinking_pct: float
    blocks_0_10_pct: int  # Excellent (no visible change)
    blocks_10_20_pct: int  # Good (barely noticeable)
    blocks_20_30_pct: int  # Acceptable (noticeable but readable)
    blocks_over_30_pct: int  # Poor (very noticeable, readability concern)
    blocks_below_8pt: int  # Critical (below minimum readable size)
    readability_score: float  # 0-1, weighted by distribution

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "avg_shrinking_pct": self.avg_shrinking_pct,
            "max_shrinking_pct": self.max_shrinking_pct,
            "blocks_0_10_pct": self.blocks_0_10_pct,
            "blocks_10_20_pct": self.blocks_10_20_pct,
            "blocks_20_30_pct": self.blocks_20_30_pct,
            "blocks_over_30_pct": self.blocks_over_30_pct,
            "blocks_below_8pt": self.blocks_below_8pt,
            "readability_score": self.readability_score,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ShrinkingMetrics":
        """Create from dictionary."""
        return cls(
            avg_shrinking_pct=data["avg_shrinking_pct"],
            max_shrinking_pct=data["max_shrinking_pct"],
            blocks_0_10_pct=data["blocks_0_10_pct"],
            blocks_10_20_pct=data["blocks_10_20_pct"],
            blocks_20_30_pct=data["blocks_20_30_pct"],
            blocks_over_30_pct=data["blocks_over_30_pct"],
            blocks_below_8pt=data["blocks_below_8pt"],
            readability_score=data["readability_score"],
        )


@dataclass
class EvaluationMetrics:
    """Comprehensive evaluation metrics for translated PDF."""
    job_id: str
    iteration: int
    timestamp: datetime

    # Visual similarity
    ssim_score: float
    pixel_diff_percentage: float

    # Text fit metrics
    overflow_blocks: int
    underflow_blocks: int
    total_blocks: int
    avg_length_ratio: float  # translated/original

    # Shrinking metrics
    shrinking: ShrinkingMetrics

    # Structural metrics
    bbox_coverage_ratio: float  # How much of original bbox is used
    spacing_deviation: float

    # Table metrics
    table_alignment_score: float
    table_structure_preserved: bool

    # Language expansion accuracy
    expected_expansion_ratio: float
    actual_expansion_ratio: float
    expansion_accuracy: float

    # Overall score
    composite_score: float

    # Additional metadata
    problematic_blocks: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)

    @property
    def overflow_rate(self) -> float:
        """Calculate overflow rate."""
        return self.overflow_blocks / max(1, self.total_blocks)

    @property
    def underflow_rate(self) -> float:
        """Calculate underflow rate."""
        return self.underflow_blocks / max(1, self.total_blocks)

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "job_id": self.job_id,
            "iteration": self.iteration,
            "timestamp": self.timestamp.isoformat(),
            "ssim_score": self.ssim_score,
            "pixel_diff_percentage": self.pixel_diff_percentage,
            "overflow_blocks": self.overflow_blocks,
            "underflow_blocks": self.underflow_blocks,
            "total_blocks": self.total_blocks,
            "avg_length_ratio": self.avg_length_ratio,
            "shrinking": self.shrinking.to_dict(),
            "bbox_coverage_ratio": self.bbox_coverage_ratio,
            "spacing_deviation": self.spacing_deviation,
            "table_alignment_score": self.table_alignment_score,
            "table_structure_preserved": self.table_structure_preserved,
            "expected_expansion_ratio": self.expected_expansion_ratio,
            "actual_expansion_ratio": self.actual_expansion_ratio,
            "expansion_accuracy": self.expansion_accuracy,
            "composite_score": self.composite_score,
            "problematic_blocks": self.problematic_blocks,
            "warnings": self.warnings,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "EvaluationMetrics":
        """Create from dictionary."""
        return cls(
            job_id=data["job_id"],
            iteration=data["iteration"],
            timestamp=datetime.fromisoformat(data["timestamp"]),
            ssim_score=data["ssim_score"],
            pixel_diff_percentage=data["pixel_diff_percentage"],
            overflow_blocks=data["overflow_blocks"],
            underflow_blocks=data["underflow_blocks"],
            total_blocks=data["total_blocks"],
            avg_length_ratio=data["avg_length_ratio"],
            shrinking=ShrinkingMetrics.from_dict(data["shrinking"]),
            bbox_coverage_ratio=data["bbox_coverage_ratio"],
            spacing_deviation=data["spacing_deviation"],
            table_alignment_score=data["table_alignment_score"],
            table_structure_preserved=data["table_structure_preserved"],
            expected_expansion_ratio=data["expected_expansion_ratio"],
            actual_expansion_ratio=data["actual_expansion_ratio"],
            expansion_accuracy=data["expansion_accuracy"],
            composite_score=data["composite_score"],
            problematic_blocks=data.get("problematic_blocks", []),
            warnings=data.get("warnings", []),
        )

    def calculate_composite_score(self, weights: Dict[str, float]) -> float:
        """
        Calculate composite score based on all metrics.

        Weights should include:
        - ssim, readability, shrinking, table, overflow,
          bbox_coverage, spacing, expansion_accuracy
        """
        score = (
            weights.get("ssim", 0.25) * self.ssim_score +
            weights.get("readability", 0.20) * self.shrinking.readability_score +
            weights.get("shrinking", 0.15) * max(0, 1 - self.shrinking.avg_shrinking_pct / 30) +
            weights.get("table", 0.12) * self.table_alignment_score +
            weights.get("overflow", 0.10) * (1 - self.overflow_rate) +
            weights.get("bbox_coverage", 0.08) * self.bbox_coverage_ratio +
            weights.get("spacing", 0.07) * max(0, 1 - self.spacing_deviation) +
            weights.get("expansion_accuracy", 0.03) * self.expansion_accuracy
        )

        # Normalize by sum of weights
        total_weight = sum(weights.values())
        return score / total_weight if total_weight > 0 else 0.0
