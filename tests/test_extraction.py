"""Test extraction stage."""

import asyncio
from pathlib import Path
import sys

# Add src to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.stages.extraction import ExtractionStage
from src.storage.database import Storage


async def test_extraction():
    """Test PDF extraction on sample file."""
    # Setup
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

    # Create extraction stage
    extraction_stage = ExtractionStage(config, storage)

    # Find a sample PDF
    pdf_dir = Path("pdf")
    sample_pdfs = list(pdf_dir.glob("*.pdf"))

    if not sample_pdfs:
        print("No sample PDFs found in pdf/ directory")
        return

    # Test first PDF
    test_pdf = sample_pdfs[0]
    print(f"\nTesting extraction on: {test_pdf.name}")
    print("=" * 60)

    # Extract
    doc = await extraction_stage.execute(test_pdf)

    # Print results
    print(f"\nDocument ID: {doc.id}")
    print(f"Pages: {doc.page_count}")
    print(f"Total text blocks: {len(doc.all_text_blocks)}")
    print(f"Translatable blocks: {len(doc.all_translatable_blocks)}")

    # Show first page details
    if doc.pages:
        page = doc.pages[0]
        print(f"\nPage 1 details:")
        print(f"  Dimensions: {page.width:.1f} x {page.height:.1f}")
        print(f"  Layout type: {page.layout_type.value}")
        print(f"  Text blocks: {len(page.text_blocks)}")
        print(f"  Tables: {len(page.tables)}")
        print(f"  Images: {len(page.images)}")

        # Show first few text blocks
        print(f"\n  Sample text blocks:")
        for i, block in enumerate(page.text_blocks[:5]):
            print(f"    {i+1}. [{block.font_name} {block.font_size:.1f}pt] {block.text[:60]}...")
            print(f"       BBox: ({block.bbox.x0:.1f}, {block.bbox.y0:.1f}) -> ({block.bbox.x1:.1f}, {block.bbox.y1:.1f})")
            print(f"       Translatable: {block.is_translatable}")

    # Save to JSON for inspection
    output_path = Path("data/test_extraction.json")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    doc.save_to_json(output_path)
    print(f"\nSaved extraction to: {output_path}")

    print("\n✓ Extraction test passed!")


if __name__ == "__main__":
    asyncio.run(test_extraction())
