"""Test evaluation stage."""

import asyncio
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).parent.parent))

# Load environment variables
from dotenv import load_dotenv
load_dotenv()

from src.stages.extraction import ExtractionStage
from src.stages.translation import TranslationStage
from src.stages.reconstruction import ReconstructionStage
from src.stages.evaluation import EvaluationStage
from src.storage.database import Storage


async def test_evaluation():
    """Test full pipeline with evaluation: extract → translate → reconstruct → evaluate."""
    print("\n" + "=" * 80)
    print("FULL PIPELINE TEST WITH EVALUATION")
    print("=" * 80)

    # Setup configurations
    extraction_config = {
        "layout_model": "pymupdf_fallback",
        "skip_image_text": True,
        "table_detection": True,
        "min_text_height": 6,
    }

    translation_config = {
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
        },
        "prompts_path": "config/prompts.yaml",
        "language_config_path": "config/languages.yaml",
        "glossary_path": "config/glossary.yaml",
    }

    reconstruction_config = {
        "use_original_as_template": True,
        "method": "overlay",
        "shrinking": {
            "minimum_font_size": 8,
            "maximum_shrinking_percentage": 30,
            "acceptable_shrinking_percentage": 15,
            "warning_threshold": 20,
        },
        "fallback_font": "Arial",
    }

    evaluation_config = {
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
    }

    storage_config = {
        "database_path": "data/metrics.db",
        "jobs_dir": "data/jobs",
        "output_dir": "data/output",
    }

    storage = Storage(storage_config)
    storage.init_database()  # Initialize database schema

    # Find a suitable test PDF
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
    print("-" * 80)

    # STAGE 1: Extract
    print("\n[Stage 1: Extraction]")
    extraction_stage = ExtractionStage(extraction_config, storage)
    doc = await extraction_stage.execute(test_pdf)
    print(f"✓ Extracted {len(doc.all_translatable_blocks)} translatable blocks")

    # Limit to first 5 blocks for quick test
    for page in doc.pages:
        page.text_blocks = page.text_blocks[:5]

    # Set target language
    doc.language_source = "en"
    doc.language_target = "es"  # English to Spanish

    # STAGE 2: Translate
    print("\n[Stage 2: Translation]")
    translation_stage = TranslationStage(translation_config, storage)
    doc = await translation_stage.execute(doc, iteration=0)
    print(f"✓ Translated {len(doc.all_translatable_blocks)} blocks")

    # STAGE 3: Reconstruct
    print("\n[Stage 3: Reconstruction]")
    reconstruction_stage = ReconstructionStage(reconstruction_config, storage)
    output_pdf = await reconstruction_stage.execute(doc, test_pdf, iteration=0)
    print(f"✓ Generated PDF: {output_pdf}")

    # STAGE 4: Evaluate
    print("\n[Stage 4: Evaluation]")
    evaluation_stage = EvaluationStage(
        {"evaluation": evaluation_config, "reconstruction": reconstruction_config},
        storage
    )
    metrics = await evaluation_stage.execute(
        doc, test_pdf, output_pdf, iteration=0
    )

    # Display results
    print("\n" + "=" * 80)
    print("EVALUATION COMPLETE!")
    print("=" * 80)
    print(f"\n📊 Final Composite Score: {metrics.composite_score:.3f}")
    print(f"\n🔍 Component Scores:")
    print(f"   • SSIM (visual similarity):  {metrics.ssim_score:.3f}")
    print(f"   • Readability:               {metrics.shrinking.readability_score:.3f}")
    print(f"   • Avg Shrinking:             {metrics.shrinking.avg_shrinking_pct:.1f}%")
    print(f"   • Table Alignment:           {metrics.table_alignment_score:.3f}")
    print(f"   • Overflow Rate:             {metrics.overflow_rate:.1%}")
    print(f"   • Bbox Coverage:             {metrics.bbox_coverage_ratio:.3f}")
    print(f"   • Spacing:                   {1.0 - metrics.spacing_deviation:.3f}")
    print(f"   • Expansion Accuracy:        {metrics.expansion_accuracy:.3f}")

    print(f"\n📈 Shrinking Distribution:")
    sm = metrics.shrinking
    print(f"   • 0-10%:  {sm.blocks_0_10_pct} blocks (excellent)")
    print(f"   • 10-20%: {sm.blocks_10_20_pct} blocks (good)")
    print(f"   • 20-30%: {sm.blocks_20_30_pct} blocks (acceptable)")
    print(f"   • >30%:   {sm.blocks_over_30_pct} blocks (poor)")
    if sm.blocks_below_8pt > 0:
        print(f"   ⚠️  WARNING: {sm.blocks_below_8pt} blocks below 8pt minimum!")

    # Check if metrics meet quality threshold
    quality_threshold = 0.96
    if metrics.composite_score >= quality_threshold:
        print(f"\n✅ PASSED: Quality threshold met ({quality_threshold})")
    else:
        print(f"\n⚠️  NEEDS REFINEMENT: Score below threshold ({quality_threshold})")
        print(f"   Suggested: Run feedback loop to improve")

    print("\n" + "=" * 80)
    print(f"\nOutput PDF: {output_pdf}")
    print(f"  open {output_pdf}")
    print("=" * 80)


if __name__ == "__main__":
    asyncio.run(test_evaluation())
