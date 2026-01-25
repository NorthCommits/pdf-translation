"""Test reconstruction stage."""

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
from src.storage.database import Storage


async def test_reconstruction():
    """Test full pipeline: extract → translate → reconstruct."""
    print("\n" + "=" * 80)
    print("FULL PIPELINE TEST: Extract → Translate → Reconstruct")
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

    storage_config = {
        "database_path": "data/metrics.db",
        "jobs_dir": "data/jobs",
        "output_dir": "data/output",
    }

    storage = Storage(storage_config)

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
    doc.language_target = "es"  # English to Spanish (1.25x expansion)

    # STAGE 2: Translate
    print("\n[Stage 2: Translation]")
    translation_stage = TranslationStage(translation_config, storage)
    doc = await translation_stage.execute(doc, iteration=0)
    print(f"✓ Translated {len(doc.all_translatable_blocks)} blocks")

    # Show translation samples
    print("\nTranslation samples:")
    for i, block in enumerate(doc.all_translatable_blocks[:3]):
        if block.translated_text:
            print(f"  {i+1}. Original: {block.text[:50]}...")
            print(f"     Spanish:  {block.translated_text[:50]}...")
            print(f"     Length ratio: {block.translation_length_ratio:.2f}")

    # STAGE 3: Reconstruct
    print("\n[Stage 3: Reconstruction]")
    reconstruction_stage = ReconstructionStage(reconstruction_config, storage)
    output_pdf = await reconstruction_stage.execute(doc, test_pdf, iteration=0)
    print(f"✓ Generated PDF: {output_pdf}")

    # Show shrinking statistics
    translatable_blocks = doc.all_translatable_blocks
    shrinking_values = [
        b.shrinking_percentage
        for b in translatable_blocks
        if b.shrinking_percentage is not None
    ]

    if shrinking_values:
        avg_shrinking = sum(shrinking_values) / len(shrinking_values)
        max_shrinking = max(shrinking_values)
        min_shrinking = min(shrinking_values)

        print("\nShrinking Statistics:")
        print(f"  Average: {avg_shrinking:.1f}%")
        print(f"  Range: {min_shrinking:.1f}% - {max_shrinking:.1f}%")

        # Detailed breakdown
        print("\n  Detailed breakdown:")
        for i, block in enumerate(translatable_blocks):
            if block.shrinking_percentage is not None:
                print(
                    f"    Block {i+1}: {block.shrinking_percentage:.1f}% shrink "
                    f"({block.font_size:.1f}pt → {block.final_font_size:.1f}pt)"
                )

    # Check output file
    if output_pdf.exists():
        size_kb = output_pdf.stat().st_size / 1024
        print(f"\nOutput PDF size: {size_kb:.1f} KB")
        print(f"Location: {output_pdf}")
    else:
        print("\n✗ ERROR: Output PDF not created!")
        return

    print("\n" + "=" * 80)
    print("✓ FULL PIPELINE TEST PASSED!")
    print("=" * 80)
    print(f"\nYou can now open the translated PDF:")
    print(f"  open {output_pdf}")


if __name__ == "__main__":
    asyncio.run(test_reconstruction())
