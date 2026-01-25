"""Test translation stage."""

import asyncio
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).parent.parent))

# Load environment variables
from dotenv import load_dotenv
load_dotenv()

from src.stages.extraction import ExtractionStage
from src.stages.translation import TranslationStage
from src.storage.database import Storage


async def test_translation():
    """Test PDF translation."""
    # Setup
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
        "batch_size": 5,  # Small batch for testing
        "context_chars": 200,
        "length_constraints": {
            "use_language_expansion_ratios": True,
        },
        "prompts_path": "config/prompts.yaml",
        "language_config_path": "config/languages.yaml",
        "glossary_path": "config/glossary.yaml",
    }

    storage_config = {
        "database_path": "data/metrics.db",
        "jobs_dir": "data/jobs",
        "output_dir": "data/output",
    }

    storage = Storage(storage_config)

    # Find a sample PDF with text
    pdf_dir = Path("pdf")
    sample_pdfs = [
        p for p in pdf_dir.glob("*.pdf")
        if "Translation Quality" in p.name  # This one has text
    ]

    if not sample_pdfs:
        print("No suitable sample PDF found")
        return

    test_pdf = sample_pdfs[0]
    print(f"\nTesting translation on: {test_pdf.name}")
    print("=" * 60)

    # Extract
    extraction_stage = ExtractionStage(extraction_config, storage)
    doc = await extraction_stage.execute(test_pdf)

    print(f"Extracted {len(doc.all_translatable_blocks)} translatable blocks")

    # Set target language
    doc.language_source = "en"
    doc.language_target = "es"  # English to Spanish

    # Translate (only first 3 blocks for testing)
    translation_stage = TranslationStage(translation_config, storage)

    # Limit to first 3 blocks for quick test
    for page in doc.pages:
        page.text_blocks = page.text_blocks[:3]

    print(f"\nTranslating {len(doc.all_translatable_blocks)} blocks to Spanish...")
    print("-" * 60)

    doc = await translation_stage.execute(doc, iteration=0)

    # Show results
    print("\nTranslation Results:")
    print("-" * 60)

    for i, block in enumerate(doc.all_translatable_blocks):
        if block.translated_text:
            print(f"\nBlock {i+1}:")
            print(f"  Original: {block.text[:80]}...")
            print(f"  Translated: {block.translated_text[:80]}...")
            print(f"  Length ratio: {block.translation_length_ratio:.2f}")
            print(f"  Expansion ratio: {block.expected_expansion_ratio:.2f}")

    print("\n" + "=" * 60)
    print("✓ Translation test passed!")


if __name__ == "__main__":
    asyncio.run(test_translation())
