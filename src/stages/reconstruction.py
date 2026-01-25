"""Stage 3: Template-based reconstruction with minimum shrinking."""

from pathlib import Path
from typing import Any, Dict

from ..models.document import Document
from ..reconstructors.template_reconstructor import TemplateReconstructor
from .base import BaseStage


class ReconstructionStage(BaseStage):
    """Stage 3: Layout reconstruction using template approach."""

    def __init__(self, config: Dict[str, Any], storage: Any):
        """Initialize reconstruction stage."""
        super().__init__(config, storage)

        self.reconstructor = TemplateReconstructor(config)
        self.output_dir = Path(storage.output_dir)

    async def execute(
        self,
        doc: Document,
        original_pdf_path: Path,
        iteration: int = 0,
    ) -> Path:
        """
        Reconstruct PDF with translated text.

        Args:
            doc: Document with translated text
            original_pdf_path: Path to original PDF (for template)
            iteration: Current iteration number

        Returns:
            Path to generated PDF
        """
        self.logger.info(f"Reconstructing PDF for document {doc.id}")

        # Generate output path
        output_filename = f"{doc.id}_iter{iteration}.pdf"
        output_path = self.output_dir / output_filename

        # Reconstruct using template
        result_path = self.reconstructor.reconstruct(
            original_pdf_path, doc, output_path
        )

        # Log shrinking statistics
        self._log_shrinking_stats(doc)

        # Save checkpoint
        self.save_checkpoint(
            doc.id,
            {
                "output_path": str(result_path),
                "iteration": iteration,
            },
        )

        self.logger.info(f"Reconstruction complete: {result_path}")

        return result_path

    def validate_input(self, doc: Document) -> bool:
        """Validate document has translated text."""
        translated_blocks = [
            b for b in doc.all_text_blocks if b.translated_text
        ]

        if not translated_blocks:
            self.logger.error("Document has no translated text")
            return False

        return True

    def _log_shrinking_stats(self, doc: Document) -> None:
        """Log shrinking statistics."""
        translatable_blocks = doc.all_translatable_blocks
        shrinking_values = [
            b.shrinking_percentage
            for b in translatable_blocks
            if b.shrinking_percentage is not None
        ]

        if not shrinking_values:
            return

        avg_shrinking = sum(shrinking_values) / len(shrinking_values)
        max_shrinking = max(shrinking_values)

        # Count blocks by shrinking level
        blocks_0_10 = sum(1 for s in shrinking_values if 0 <= s < 10)
        blocks_10_20 = sum(1 for s in shrinking_values if 10 <= s < 20)
        blocks_20_30 = sum(1 for s in shrinking_values if 20 <= s < 30)
        blocks_over_30 = sum(1 for s in shrinking_values if s >= 30)

        # Count blocks below minimum size
        blocks_below_8pt = sum(
            1
            for b in translatable_blocks
            if b.final_font_size and b.final_font_size < 8
        )

        self.logger.info(
            f"Shrinking stats: avg={avg_shrinking:.1f}%, max={max_shrinking:.1f}%"
        )
        self.logger.info(
            f"  0-10%: {blocks_0_10}, "
            f"10-20%: {blocks_10_20}, "
            f"20-30%: {blocks_20_30}, "
            f">30%: {blocks_over_30}"
        )

        if blocks_below_8pt > 0:
            self.logger.warning(
                f"  WARNING: {blocks_below_8pt} blocks below 8pt minimum size"
            )
