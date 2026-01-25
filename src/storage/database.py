"""SQLite database management for metrics and patterns."""

import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from ..models.metrics import EvaluationMetrics, ShrinkingMetrics


class Database:
    """SQLite database manager."""

    def __init__(self, db_path: Path):
        """Initialize database connection."""
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.conn: Optional[sqlite3.Connection] = None

    def connect(self) -> sqlite3.Connection:
        """Create database connection."""
        if self.conn is None:
            self.conn = sqlite3.connect(str(self.db_path))
            self.conn.row_factory = sqlite3.Row
        return self.conn

    def close(self) -> None:
        """Close database connection."""
        if self.conn:
            self.conn.close()
            self.conn = None

    def init_schema(self) -> None:
        """Initialize database schema."""
        conn = self.connect()
        cursor = conn.cursor()

        # Metrics table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS metrics (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                job_id TEXT NOT NULL,
                iteration INTEGER NOT NULL,
                timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,

                -- Visual metrics
                ssim_score REAL,
                pixel_diff_percentage REAL,

                -- Text metrics
                overflow_blocks INTEGER,
                underflow_blocks INTEGER,
                total_blocks INTEGER,
                avg_length_ratio REAL,

                -- Shrinking metrics
                avg_shrinking_pct REAL,
                max_shrinking_pct REAL,
                blocks_0_10_pct INTEGER,
                blocks_10_20_pct INTEGER,
                blocks_20_30_pct INTEGER,
                blocks_over_30_pct INTEGER,
                blocks_below_8pt INTEGER,
                readability_score REAL,

                -- Structural metrics
                bbox_coverage_ratio REAL,
                spacing_deviation REAL,

                -- Table metrics
                table_alignment_score REAL,
                table_structure_preserved BOOLEAN,

                -- Language expansion
                expected_expansion_ratio REAL,
                actual_expansion_ratio REAL,
                expansion_accuracy REAL,

                -- Overall
                composite_score REAL,

                UNIQUE(job_id, iteration)
            )
        """)

        # Indexes for metrics
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_metrics_job ON metrics(job_id)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_metrics_score ON metrics(composite_score DESC)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_metrics_timestamp ON metrics(timestamp DESC)")

        # Translation patterns (for learning)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS translation_patterns (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                source_text TEXT NOT NULL,
                translated_text TEXT NOT NULL,
                source_lang TEXT NOT NULL,
                target_lang TEXT NOT NULL,
                length_ratio REAL,
                success_score REAL,
                context_type TEXT,
                job_id TEXT,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # Indexes for translation patterns
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_patterns_lang
            ON translation_patterns(source_lang, target_lang)
        """)
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_patterns_score
            ON translation_patterns(success_score DESC)
        """)

        # Jobs metadata
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS jobs (
                id TEXT PRIMARY KEY,
                pdf_path TEXT NOT NULL,
                source_lang TEXT,
                target_lang TEXT,
                status TEXT,
                current_iteration INTEGER DEFAULT 0,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                error_message TEXT
            )
        """)

        cursor.execute("CREATE INDEX IF NOT EXISTS idx_jobs_status ON jobs(status)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_jobs_created ON jobs(created_at DESC)")

        conn.commit()

    def save_metrics(self, metrics: EvaluationMetrics) -> int:
        """Save evaluation metrics to database."""
        conn = self.connect()
        cursor = conn.cursor()

        cursor.execute("""
            INSERT OR REPLACE INTO metrics (
                job_id, iteration, timestamp,
                ssim_score, pixel_diff_percentage,
                overflow_blocks, underflow_blocks, total_blocks, avg_length_ratio,
                avg_shrinking_pct, max_shrinking_pct,
                blocks_0_10_pct, blocks_10_20_pct, blocks_20_30_pct,
                blocks_over_30_pct, blocks_below_8pt, readability_score,
                bbox_coverage_ratio, spacing_deviation,
                table_alignment_score, table_structure_preserved,
                expected_expansion_ratio, actual_expansion_ratio, expansion_accuracy,
                composite_score
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            metrics.job_id, metrics.iteration, metrics.timestamp,
            metrics.ssim_score, metrics.pixel_diff_percentage,
            metrics.overflow_blocks, metrics.underflow_blocks, metrics.total_blocks, metrics.avg_length_ratio,
            metrics.shrinking.avg_shrinking_pct, metrics.shrinking.max_shrinking_pct,
            metrics.shrinking.blocks_0_10_pct, metrics.shrinking.blocks_10_20_pct,
            metrics.shrinking.blocks_20_30_pct, metrics.shrinking.blocks_over_30_pct,
            metrics.shrinking.blocks_below_8pt, metrics.shrinking.readability_score,
            metrics.bbox_coverage_ratio, metrics.spacing_deviation,
            metrics.table_alignment_score, metrics.table_structure_preserved,
            metrics.expected_expansion_ratio, metrics.actual_expansion_ratio, metrics.expansion_accuracy,
            metrics.composite_score
        ))

        conn.commit()
        return cursor.lastrowid

    def get_metrics(self, job_id: str, iteration: int) -> Optional[EvaluationMetrics]:
        """Get metrics for a specific job and iteration."""
        conn = self.connect()
        cursor = conn.cursor()

        cursor.execute("""
            SELECT * FROM metrics WHERE job_id = ? AND iteration = ?
        """, (job_id, iteration))

        row = cursor.fetchone()
        if not row:
            return None

        # Reconstruct ShrinkingMetrics
        shrinking = ShrinkingMetrics(
            avg_shrinking_pct=row["avg_shrinking_pct"],
            max_shrinking_pct=row["max_shrinking_pct"],
            blocks_0_10_pct=row["blocks_0_10_pct"],
            blocks_10_20_pct=row["blocks_10_20_pct"],
            blocks_20_30_pct=row["blocks_20_30_pct"],
            blocks_over_30_pct=row["blocks_over_30_pct"],
            blocks_below_8pt=row["blocks_below_8pt"],
            readability_score=row["readability_score"],
        )

        # Reconstruct EvaluationMetrics
        metrics = EvaluationMetrics(
            job_id=row["job_id"],
            iteration=row["iteration"],
            timestamp=datetime.fromisoformat(row["timestamp"]),
            ssim_score=row["ssim_score"],
            pixel_diff_percentage=row["pixel_diff_percentage"],
            overflow_blocks=row["overflow_blocks"],
            underflow_blocks=row["underflow_blocks"],
            total_blocks=row["total_blocks"],
            avg_length_ratio=row["avg_length_ratio"],
            shrinking=shrinking,
            bbox_coverage_ratio=row["bbox_coverage_ratio"],
            spacing_deviation=row["spacing_deviation"],
            table_alignment_score=row["table_alignment_score"],
            table_structure_preserved=bool(row["table_structure_preserved"]),
            expected_expansion_ratio=row["expected_expansion_ratio"],
            actual_expansion_ratio=row["actual_expansion_ratio"],
            expansion_accuracy=row["expansion_accuracy"],
            composite_score=row["composite_score"],
        )

        return metrics

    def get_all_metrics(self, job_id: str) -> List[EvaluationMetrics]:
        """Get all metrics for a job, ordered by iteration."""
        conn = self.connect()
        cursor = conn.cursor()

        cursor.execute("""
            SELECT * FROM metrics WHERE job_id = ? ORDER BY iteration
        """, (job_id,))

        rows = cursor.fetchall()
        metrics_list = []

        for row in rows:
            shrinking = ShrinkingMetrics(
                avg_shrinking_pct=row["avg_shrinking_pct"],
                max_shrinking_pct=row["max_shrinking_pct"],
                blocks_0_10_pct=row["blocks_0_10_pct"],
                blocks_10_20_pct=row["blocks_10_20_pct"],
                blocks_20_30_pct=row["blocks_20_30_pct"],
                blocks_over_30_pct=row["blocks_over_30_pct"],
                blocks_below_8pt=row["blocks_below_8pt"],
                readability_score=row["readability_score"],
            )

            metrics = EvaluationMetrics(
                job_id=row["job_id"],
                iteration=row["iteration"],
                timestamp=datetime.fromisoformat(row["timestamp"]),
                ssim_score=row["ssim_score"],
                pixel_diff_percentage=row["pixel_diff_percentage"],
                overflow_blocks=row["overflow_blocks"],
                underflow_blocks=row["underflow_blocks"],
                total_blocks=row["total_blocks"],
                avg_length_ratio=row["avg_length_ratio"],
                shrinking=shrinking,
                bbox_coverage_ratio=row["bbox_coverage_ratio"],
                spacing_deviation=row["spacing_deviation"],
                table_alignment_score=row["table_alignment_score"],
                table_structure_preserved=bool(row["table_structure_preserved"]),
                expected_expansion_ratio=row["expected_expansion_ratio"],
                actual_expansion_ratio=row["actual_expansion_ratio"],
                expansion_accuracy=row["expansion_accuracy"],
                composite_score=row["composite_score"],
            )
            metrics_list.append(metrics)

        return metrics_list

    def save_translation_pattern(
        self,
        source_text: str,
        translated_text: str,
        source_lang: str,
        target_lang: str,
        length_ratio: float,
        success_score: float,
        context_type: str,
        job_id: str,
    ) -> int:
        """Save successful translation pattern for learning."""
        conn = self.connect()
        cursor = conn.cursor()

        cursor.execute("""
            INSERT INTO translation_patterns (
                source_text, translated_text, source_lang, target_lang,
                length_ratio, success_score, context_type, job_id
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (source_text, translated_text, source_lang, target_lang,
              length_ratio, success_score, context_type, job_id))

        conn.commit()
        return cursor.lastrowid

    def get_successful_patterns(
        self,
        source_lang: str,
        target_lang: str,
        context_type: Optional[str] = None,
        min_score: float = 0.85,
        limit: int = 10,
    ) -> List[Dict[str, Any]]:
        """Get successful translation patterns for few-shot learning."""
        conn = self.connect()
        cursor = conn.cursor()

        if context_type:
            cursor.execute("""
                SELECT source_text, translated_text, length_ratio, success_score
                FROM translation_patterns
                WHERE source_lang = ? AND target_lang = ?
                  AND context_type = ?
                  AND success_score >= ?
                ORDER BY success_score DESC
                LIMIT ?
            """, (source_lang, target_lang, context_type, min_score, limit))
        else:
            cursor.execute("""
                SELECT source_text, translated_text, length_ratio, success_score
                FROM translation_patterns
                WHERE source_lang = ? AND target_lang = ?
                  AND success_score >= ?
                ORDER BY success_score DESC
                LIMIT ?
            """, (source_lang, target_lang, min_score, limit))

        rows = cursor.fetchall()
        return [dict(row) for row in rows]


class Storage:
    """High-level storage manager combining database and file system."""

    def __init__(self, config: Dict[str, Any]):
        """Initialize storage manager."""
        self.config = config
        self.db_path = Path(config.get("database_path", "data/metrics.db"))
        self.jobs_dir = Path(config.get("jobs_dir", "data/jobs"))
        self.output_dir = Path(config.get("output_dir", "data/output"))
        self.images_dir = Path(config.get("images_dir", "data/images"))
        self.cache_dir = Path(config.get("cache_dir", "data/cache"))

        # Create directories
        for dir_path in [self.jobs_dir, self.output_dir, self.images_dir, self.cache_dir]:
            dir_path.mkdir(parents=True, exist_ok=True)

        # Initialize database
        self.db = Database(self.db_path)

    def init_database(self) -> None:
        """Initialize database schema."""
        self.db.init_schema()

    def get_connection(self) -> sqlite3.Connection:
        """Get database connection."""
        return self.db.connect()

    def save_metrics(self, metrics: EvaluationMetrics) -> int:
        """Save evaluation metrics."""
        return self.db.save_metrics(metrics)

    def get_metrics(self, job_id: str, iteration: int) -> Optional[EvaluationMetrics]:
        """Get metrics for specific iteration."""
        return self.db.get_metrics(job_id, iteration)

    def get_all_metrics(self, job_id: str) -> List[EvaluationMetrics]:
        """Get all metrics for a job."""
        return self.db.get_all_metrics(job_id)

    def save_checkpoint(self, job_id: str, stage_name: str, data: Any) -> None:
        """Save stage checkpoint."""
        checkpoint_file = self.jobs_dir / job_id / f"{stage_name}.json"
        checkpoint_file.parent.mkdir(parents=True, exist_ok=True)

        import json
        checkpoint_file.write_text(json.dumps(data, indent=2, default=str))

    def load_checkpoint(self, job_id: str, stage_name: str) -> Optional[Any]:
        """Load stage checkpoint."""
        checkpoint_file = self.jobs_dir / job_id / f"{stage_name}.json"

        if not checkpoint_file.exists():
            return None

        import json
        return json.loads(checkpoint_file.read_text())

    def close(self) -> None:
        """Close storage connections."""
        self.db.close()
