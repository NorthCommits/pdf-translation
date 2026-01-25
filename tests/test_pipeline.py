"""Test full translation pipeline with feedback loop."""

import asyncio
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).parent.parent))

# Load environment variables
from dotenv import load_dotenv
load_dotenv()

from src.core.pipeline import TranslationPipeline
from src.storage.database import Storage


async def test_pipeline():
    """Test complete 5-stage pipeline with feedback loop."""
    print("\n" + "=" * 80)
    print("FULL 5-STAGE PIPELINE TEST WITH FEEDBACK LOOP")
    print("=" * 80)

    # Full pipeline configuration
    config = {
        "extraction": {
            "layout_model": "pymupdf_fallback",
            "skip_image_text": True,
            "table_detection": True,
            "min_text_height": 6,
        },
        "translation": {
            "openai": {
                "model": "gpt-4o",
                "api_key_env": "OPENAI_API_KEY",
                "temperature": 0.3,
                "max_tokens": 2000,
                "timeout": 60,
                "retry_attempts": 3,
            },
            "batch_size": 5,
            "context_chars": 200,
            "length_constraints": {
                "use_language_expansion_ratios": True,
                "base_multiplier": 1.0,
            },
            "prompts_path": "config/prompts.yaml",
            "language_config_path": "config/languages.yaml",
            "glossary_path": "config/glossary.yaml",
        },
        "reconstruction": {
            "use_original_as_template": True,
            "method": "overlay",
            "shrinking": {
                "minimum_font_size": 8,
                "maximum_shrinking_percentage": 30,
                "acceptable_shrinking_percentage": 15,
                "warning_threshold": 20,
            },
            "fallback_font": "Arial",
        },
        "evaluation": {
            "visual": {
                "dpi": 150,
            },
            "scoring_weights": {
                "ssim": 0.25,
                "readability": 0.20,
                "shrinking": 0.15,
                "table": 0.12,
                "overflow": 0.10,
                "bbox_coverage": 0.08,
                "spacing": 0.07,
                "expansion_accuracy": 0.03,
            },
        },
        "feedback": {
            "enabled": True,
            "max_iterations": 3,
            "quality_threshold": 0.96,
        },
        "storage": {
            "database_path": "data/metrics.db",
            "jobs_dir": "data/jobs",
            "output_dir": "data/output",
        },
    }

    # Initialize storage
    storage = Storage(config["storage"])
    storage.init_database()

    # Find test PDF
    pdf_dir = Path("pdf")
    sample_pdfs = [
        p for p in pdf_dir.glob("*.pdf")
        if "Translation Quality" in p.name
    ]

    if not sample_pdfs:
        print("No suitable sample PDF found")
        return

    test_pdf = sample_pdfs[0]
    print(f"\nTest PDF: {test_pdf.name}")
    print(f"Target language: Spanish (es)")
    print("-" * 80)

    # Create pipeline
    pipeline = TranslationPipeline(config, storage)

    # Run translation
    result = await pipeline.translate(
        pdf_path=test_pdf,
        target_language="es",
        source_language="en",
    )

    # Display results
    print("\n" + "=" * 80)
    print("PIPELINE EXECUTION COMPLETE")
    print("=" * 80)
    print(f"\n📊 Results:")
    print(f"   • Job ID: {result['job_id']}")
    print(f"   • Total iterations: {result['total_iterations']}")
    print(f"   • Final composite score: {result['composite_score']:.3f}")
    print(f"   • Output PDF: {result['final_pdf_path']}")

    # Check quality
    if result['composite_score'] >= config["feedback"]["quality_threshold"]:
        print(f"\n✅ SUCCESS: Quality threshold met!")
    else:
        print(f"\n⚠️  Quality below threshold, but max iterations reached")

    # Show metrics
    if result['final_metrics']:
        metrics = result['final_metrics']
        print(f"\n📈 Final Metrics:")
        print(f"   • SSIM: {metrics.ssim_score:.3f}")
        print(f"   • Readability: {metrics.shrinking.readability_score:.3f}")
        print(f"   • Avg Shrinking: {metrics.shrinking.avg_shrinking_pct:.1f}%")
        print(f"   • Overflow Rate: {metrics.overflow_rate:.1%}")
        print(f"   • Table Alignment: {metrics.table_alignment_score:.3f}")

        print(f"\n📉 Shrinking Distribution:")
        sm = metrics.shrinking
        print(f"   • 0-10%:  {sm.blocks_0_10_pct} blocks")
        print(f"   • 10-20%: {sm.blocks_10_20_pct} blocks")
        print(f"   • 20-30%: {sm.blocks_20_30_pct} blocks")
        print(f"   • >30%:   {sm.blocks_over_30_pct} blocks")
        if sm.blocks_below_8pt > 0:
            print(f"   ⚠️  {sm.blocks_below_8pt} blocks below 8pt!")

    print("\n" + "=" * 80)
    print(f"\nYou can view the translated PDF:")
    print(f"  open {result['final_pdf_path']}")
    print("=" * 80)


if __name__ == "__main__":
    asyncio.run(test_pipeline())
