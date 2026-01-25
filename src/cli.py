"""Command-line interface for PDF translation system."""

import asyncio
import sys
from pathlib import Path
from typing import Optional

import click
import yaml
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

from .core.pipeline import TranslationPipeline
from .storage.database import Storage


@click.group()
@click.version_option(version="1.0.0")
def cli():
    """PDF Translation System with Layout Preservation and Feedback Loop."""
    pass


@cli.command()
@click.argument("pdf_path", type=click.Path(exists=True, path_type=Path))
@click.option(
    "--target",
    "-t",
    required=True,
    help="Target language code (e.g., es, fr, de, ja, zh)",
)
@click.option(
    "--source",
    "-s",
    default="en",
    help="Source language code (default: en)",
)
@click.option(
    "--config",
    "-c",
    type=click.Path(exists=True, path_type=Path),
    default="config/default_config.yaml",
    help="Path to configuration file",
)
@click.option(
    "--no-feedback",
    is_flag=True,
    help="Disable feedback loop (single-pass translation)",
)
@click.option(
    "--quality",
    "-q",
    type=float,
    help="Quality threshold (0-1, default: 0.96)",
)
@click.option(
    "--max-iterations",
    "-m",
    type=int,
    help="Maximum feedback iterations (default: 3)",
)
@click.option(
    "--output",
    "-o",
    type=click.Path(path_type=Path),
    help="Output PDF path (default: data/output/<job_id>_iter<N>.pdf)",
)
def translate(
    pdf_path: Path,
    target: str,
    source: str,
    config: Path,
    no_feedback: bool,
    quality: Optional[float],
    max_iterations: Optional[int],
    output: Optional[Path],
):
    """
    Translate a PDF while preserving layout.

    Examples:
      # Basic translation to Spanish
      pdf-translate translate document.pdf --target es

      # High-quality translation with custom settings
      pdf-translate translate doc.pdf -t ja -q 0.9 -m 5

      # Single-pass without feedback loop
      pdf-translate translate doc.pdf -t de --no-feedback
    """
    click.echo(f"\n🔄 Translating: {pdf_path.name}")
    click.echo(f"📝 Language: {source} → {target}")

    # Load configuration
    try:
        with open(config) as f:
            full_config = yaml.safe_load(f)
    except Exception as e:
        click.echo(f"❌ Error loading config: {e}", err=True)
        sys.exit(1)

    # Override config with CLI options
    if no_feedback:
        full_config.setdefault("feedback", {})["enabled"] = False

    if quality is not None:
        full_config.setdefault("feedback", {})["quality_threshold"] = quality

    if max_iterations is not None:
        full_config.setdefault("feedback", {})["max_iterations"] = max_iterations

    # Initialize storage
    storage_config = full_config.get("storage", {
        "database_path": "data/metrics.db",
        "jobs_dir": "data/jobs",
        "output_dir": "data/output",
    })
    storage = Storage(storage_config)
    storage.init_database()

    # Create pipeline
    pipeline = TranslationPipeline(full_config, storage)

    # Run translation
    async def run():
        result = await pipeline.translate(
            pdf_path=pdf_path,
            target_language=target,
            source_language=source,
        )
        return result

    try:
        result = asyncio.run(run())

        # Display results
        click.echo(f"\n✅ Translation complete!")
        click.echo(f"📊 Job ID: {result['job_id']}")
        click.echo(f"🔄 Iterations: {result['total_iterations']}")
        click.echo(f"⭐ Quality Score: {result['composite_score']:.3f}")
        click.echo(f"📄 Output: {result['final_pdf_path']}")

        # Copy to custom output if specified
        if output:
            import shutil
            output.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(result['final_pdf_path'], output)
            click.echo(f"📋 Copied to: {output}")

    except Exception as e:
        click.echo(f"❌ Translation failed: {e}", err=True)
        sys.exit(1)


@cli.command()
def init():
    """Initialize the PDF translation system."""
    click.echo("🔧 Initializing PDF translation system...")

    # Create directories
    dirs = ["data/jobs", "data/output", "data/images", "data/cache"]
    for dir_path in dirs:
        Path(dir_path).mkdir(parents=True, exist_ok=True)
        click.echo(f"   ✓ Created: {dir_path}")

    # Initialize database
    storage = Storage({
        "database_path": "data/metrics.db",
        "jobs_dir": "data/jobs",
        "output_dir": "data/output",
    })
    storage.init_database()
    click.echo(f"   ✓ Initialized database: data/metrics.db")

    # Check for config files
    config_files = [
        "config/default_config.yaml",
        "config/languages.yaml",
        "config/prompts.yaml",
        "config/glossary.yaml",
    ]
    for config_file in config_files:
        if Path(config_file).exists():
            click.echo(f"   ✓ Found: {config_file}")
        else:
            click.echo(f"   ⚠️  Missing: {config_file}", err=True)

    # Check for .env file
    if Path(".env").exists():
        click.echo(f"   ✓ Found: .env (OPENAI_API_KEY configured)")
    else:
        click.echo(f"   ⚠️  Missing: .env (create with OPENAI_API_KEY)", err=True)

    click.echo("\n✅ Initialization complete!")


@cli.command()
@click.option("--limit", "-l", type=int, default=10, help="Number of jobs to show")
def list_jobs(limit: int):
    """List recent translation jobs."""
    import sqlite3

    db_path = Path("data/metrics.db")
    if not db_path.exists():
        click.echo("❌ No database found. Run 'init' first.", err=True)
        return

    conn = sqlite3.connect(str(db_path))
    cursor = conn.cursor()

    cursor.execute("""
        SELECT DISTINCT job_id, MAX(iteration) as max_iter, MAX(timestamp) as last_updated
        FROM metrics
        GROUP BY job_id
        ORDER BY last_updated DESC
        LIMIT ?
    """, (limit,))

    jobs = cursor.fetchall()
    conn.close()

    if not jobs:
        click.echo("📭 No jobs found.")
        return

    click.echo(f"\n📋 Recent jobs (showing {len(jobs)}):\n")
    for job_id, max_iter, timestamp in jobs:
        click.echo(f"  • {job_id}")
        click.echo(f"    Iterations: {max_iter + 1}, Last updated: {timestamp}\n")


@cli.command()
@click.argument("job_id")
def status(job_id: str):
    """Show detailed status for a translation job."""
    import sqlite3

    db_path = Path("data/metrics.db")
    if not db_path.exists():
        click.echo("❌ No database found.", err=True)
        return

    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    cursor.execute("""
        SELECT * FROM metrics
        WHERE job_id = ?
        ORDER BY iteration ASC
    """, (job_id,))

    rows = cursor.fetchall()
    conn.close()

    if not rows:
        click.echo(f"❌ Job not found: {job_id}", err=True)
        return

    click.echo(f"\n📊 Job: {job_id}\n")
    click.echo(f"Total iterations: {len(rows)}\n")

    for row in rows:
        iter_num = row["iteration"]
        click.echo(f"Iteration {iter_num}:")
        click.echo(f"  Composite Score: {row['composite_score']:.3f}")
        click.echo(f"  SSIM: {row['ssim_score']:.3f}")
        click.echo(f"  Avg Shrinking: {row['avg_shrinking_pct']:.1f}%")
        click.echo(f"  Readability: {row['readability_score']:.3f}")
        click.echo(f"  Timestamp: {row['timestamp']}\n")


@cli.command()
@click.option(
    "--metric",
    type=click.Choice(["score", "shrinking", "readability", "ssim"]),
    default="score",
    help="Metric to analyze",
)
@click.option("--limit", "-l", type=int, default=20, help="Number of results")
def analyze(metric: str, limit: int):
    """Analyze metrics across all jobs."""
    import sqlite3

    db_path = Path("data/metrics.db")
    if not db_path.exists():
        click.echo("❌ No database found.", err=True)
        return

    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    metric_column = {
        "score": "composite_score",
        "shrinking": "avg_shrinking_pct",
        "readability": "readability_score",
        "ssim": "ssim_score",
    }[metric]

    cursor.execute(f"""
        SELECT job_id, iteration, {metric_column}, timestamp
        FROM metrics
        ORDER BY {metric_column} DESC
        LIMIT ?
    """, (limit,))

    rows = cursor.fetchall()
    conn.close()

    if not rows:
        click.echo("📭 No data found.")
        return

    click.echo(f"\n📈 Top {len(rows)} by {metric}:\n")
    for i, row in enumerate(rows, 1):
        value = row[metric_column]
        click.echo(f"{i:2d}. {row['job_id'][:12]}... (iter {row['iteration']})")
        click.echo(f"    {metric.capitalize()}: {value:.3f}\n")


if __name__ == "__main__":
    cli()
