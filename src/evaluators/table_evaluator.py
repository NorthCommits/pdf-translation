"""Table alignment evaluator."""

from typing import Dict, List

import numpy as np

from ..models.document import Document, Table


class TableEvaluator:
    """Evaluate table structure preservation."""

    def __init__(self, config: dict):
        """
        Initialize table evaluator.

        Args:
            config: Evaluation configuration
        """
        self.position_tolerance = 5.0  # Allow 5 pixels deviation

    def evaluate(self, doc: Document) -> Dict:
        """
        Evaluate table alignment for document.

        Args:
            doc: Document with tables

        Returns:
            Dict with table alignment metrics
        """
        # Collect all tables
        tables = []
        for page in doc.pages:
            tables.extend(page.tables)

        if not tables:
            # No tables - perfect score
            return {
                "table_alignment_score": 1.0,
                "num_tables": 0,
                "misaligned_tables": [],
            }

        # For now, we don't have "before/after" comparison
        # So we'll score based on internal consistency of table structure
        table_scores = []
        misaligned_tables = []

        for table in tables:
            score = self._evaluate_table_structure(table)
            table_scores.append(score)

            if score < 0.8:
                misaligned_tables.append(
                    {
                        "page": table.page_num,
                        "bbox": {
                            "x0": table.bbox.x0,
                            "y0": table.bbox.y0,
                            "x1": table.bbox.x1,
                            "y1": table.bbox.y1,
                        },
                        "score": score,
                        "num_rows": table.num_rows,
                        "num_cols": table.num_cols,
                    }
                )

        # Average score
        avg_score = float(np.mean(table_scores)) if table_scores else 1.0

        return {
            "table_alignment_score": avg_score,
            "num_tables": len(tables),
            "misaligned_tables": misaligned_tables,
        }

    def _evaluate_table_structure(self, table: Table) -> float:
        """
        Evaluate internal consistency of table structure.

        Args:
            table: Table to evaluate

        Returns:
            Score (0-1)
        """
        if not table.cells or table.num_rows == 0 or table.num_cols == 0:
            return 1.0  # Empty table, no issues

        # Check if cells form a consistent grid
        # Group cells by row and column
        row_ys = {}  # row_idx -> [y0 values]
        col_xs = {}  # col_idx -> [x0 values]

        for cell in table.cells:
            row_idx = cell.row_idx
            col_idx = cell.col_idx

            if row_idx not in row_ys:
                row_ys[row_idx] = []
            row_ys[row_idx].append(cell.bbox.y0)

            if col_idx not in col_xs:
                col_xs[col_idx] = []
            col_xs[col_idx].append(cell.bbox.x0)

        # Calculate consistency: rows should have similar y0, cols should have similar x0
        row_deviations = []
        for y_values in row_ys.values():
            if len(y_values) > 1:
                std_dev = float(np.std(y_values))
                row_deviations.append(std_dev)

        col_deviations = []
        for x_values in col_xs.values():
            if len(x_values) > 1:
                std_dev = float(np.std(x_values))
                col_deviations.append(std_dev)

        # Average deviation
        avg_row_dev = float(np.mean(row_deviations)) if row_deviations else 0.0
        avg_col_dev = float(np.mean(col_deviations)) if col_deviations else 0.0
        avg_deviation = (avg_row_dev + avg_col_dev) / 2

        # Convert deviation to score
        # 0 deviation = 1.0 score
        # 10+ pixels deviation = 0.0 score
        score = max(0.0, 1.0 - (avg_deviation / 10.0))

        return score
