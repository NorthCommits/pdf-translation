"""Test extraction on all sample PDFs."""

import asyncio
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.stages.extraction import ExtractionStage
from src.storage.database import Storage


async def test_all_pdfs():
    """Test PDF extraction on all sample files."""
    config = {
        "layout_model": "pymupdf_fallback",
        "skip_image_text": True,
        "table_detection": True,
        "min_text_height": 6,
    }

    storage_config = {
        "database_path": "data/metrics.db",
        "jobs_dir": "data/jobs",
        "output_dir": "data/output",
    }

    storage = Storage(storage_config)
    extraction_stage = ExtractionStage(config, storage)

    # Find all PDFs
    pdf_dir = Path("pdf")
    sample_pdfs = list(pdf_dir.glob("*.pdf"))

    print(f"Found {len(sample_pdfs)} PDFs to test\n")
    print("=" * 80)

    for pdf_path in sample_pdfs:
        print(f"\n{pdf_path.name}")
        print("-" * 80)

        try:
            doc = await extraction_stage.execute(pdf_path)

            print(f"  Pages: {doc.page_count}")
            print(f"  Total blocks: {len(doc.all_text_blocks)}")
            print(f"  Translatable: {len(doc.all_translatable_blocks)}")

            if doc.pages:
                page = doc.pages[0]
                print(f"  Tables: {len(page.tables)}")
                print(f"  Images: {len(page.images)}")
                print(f"  Layout: {page.layout_type.value}")

                # Show first text block if exists
                if page.text_blocks:
                    block = page.text_blocks[0]
                    print(f"  Sample: {block.text[:80]}...")

        except Exception as e:
            print(f"  ERROR: {e}")

    print("\n" + "=" * 80)
    print("✓ Extraction tests complete!")


if __name__ == "__main__":
    asyncio.run(test_all_pdfs())
