"""Evaluators for quality assessment."""

from .shrinking_evaluator import ShrinkingEvaluator
from .structural_evaluator import StructuralEvaluator
from .table_evaluator import TableEvaluator
from .text_evaluator import TextEvaluator
from .visual_evaluator import VisualEvaluator

__all__ = [
    "VisualEvaluator",
    "ShrinkingEvaluator",
    "TextEvaluator",
    "TableEvaluator",
    "StructuralEvaluator",
]
