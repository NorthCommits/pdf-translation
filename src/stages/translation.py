"""Stage 2: Translation with language-aware constraints."""

import asyncio
from pathlib import Path
from typing import Any, Dict, List, Optional

from ..models.document import Document, Page, TextBlock
from ..models.translation_unit import TableContext, TranslationUnit
from ..translators.glossary_manager import GlossaryManager
from ..translators.language_manager import LanguageManager
from ..translators.openai_translator import OpenAITranslator
from ..translators.prompt_builder import PromptBuilder
from ..utils.font_utils import calculate_max_chars, calculate_min_chars
from .base import BaseStage


class TranslationStage(BaseStage):
    """Stage 2: Translation with language-aware constraints."""

    def __init__(self, config: Dict[str, Any], storage: Any):
        """Initialize translation stage."""
        super().__init__(config, storage)

        # Load configurations
        prompts_path = Path(config.get("prompts_path", "config/prompts.yaml"))
        language_path = Path(config.get("language_config_path", "config/languages.yaml"))
        glossary_path = Path(config.get("glossary_path", "config/glossary.yaml"))

        # Initialize components
        self.prompt_builder = PromptBuilder(prompts_path)
        self.language_manager = LanguageManager(language_path)
        self.glossary_manager = GlossaryManager(glossary_path)
        self.translator = OpenAITranslator(config["openai"], self.prompt_builder)

        self.batch_size = config.get("batch_size", 10)
        self.context_chars = config.get("context_chars", 200)
        self.use_expansion_ratios = config.get("length_constraints", {}).get(
            "use_language_expansion_ratios", True
        )

    async def execute(
        self,
        doc: Document,
        iteration: int = 0,
    ) -> Document:
        """
        Translate document with layout constraints.

        Args:
            doc: Document to translate
            iteration: Current iteration (for feedback loop)

        Returns:
            Document with translations
        """
        self.logger.info(
            f"Translating document {doc.id} (iteration {iteration}): "
            f"{doc.language_source} → {doc.language_target}"
        )

        # Get language expansion ratio
        expansion_ratio = 1.0
        if self.use_expansion_ratios:
            expansion_ratio = self.language_manager.get_expansion_ratio(
                doc.language_source or "en",
                doc.language_target,
            )
            self.logger.info(f"Expansion ratio: {expansion_ratio:.2f}")

            # Set initial conciseness level based on expansion
            conciseness_prompt = self.language_manager.get_conciseness_prompt(
                expansion_ratio
            )
            if conciseness_prompt and iteration == 0:
                # Add conciseness constraint for first iteration
                level_name, _ = self.language_manager.get_conciseness_level(
                    expansion_ratio
                )
                # Map level name to constraint name
                constraint_map = {
                    "minor": "level_1_minor",
                    "moderate": "level_2_moderate",
                    "aggressive": "level_3_aggressive",
                    "critical": "level_4_critical",
                }
                if level_name in constraint_map:
                    self.prompt_builder.add_constraint(constraint_map[level_name])

        # Prepare translation units
        units = self._prepare_translation_units(doc, expansion_ratio)

        self.logger.info(f"Prepared {len(units)} translation units")

        # Translate in batches
        all_results = []
        for i in range(0, len(units), self.batch_size):
            batch = units[i : i + self.batch_size]

            # Get glossary texts for batch
            glossary_texts = [
                self.glossary_manager.format_for_prompt(unit.glossary_terms)
                for unit in batch
            ]

            # Translate batch
            self.logger.info(
                f"Translating batch {i//self.batch_size + 1} "
                f"({len(batch)} units)..."
            )

            results = await self.translator.translate_batch(batch, glossary_texts)
            all_results.extend(results)

            # Small delay between batches to avoid rate limits
            if i + self.batch_size < len(units):
                await asyncio.sleep(0.5)

        # Apply translations to document
        doc = self._apply_translations(doc, units, all_results)

        # Save checkpoint
        self.save_checkpoint(doc.id, doc.to_dict())

        self.logger.info(
            f"Translation complete: {len(all_results)} blocks translated"
        )

        return doc

    def validate_input(self, doc: Document) -> bool:
        """Validate document has target language set."""
        if not doc.language_target:
            self.logger.error("Document has no target language set")
            return False

        if not doc.all_translatable_blocks:
            self.logger.warning("Document has no translatable blocks")
            return False

        return True

    def _prepare_translation_units(
        self,
        doc: Document,
        expansion_ratio: float,
    ) -> List[TranslationUnit]:
        """Prepare translation units with context and constraints."""
        units = []

        for page in doc.pages:
            # Get translatable blocks
            translatable_blocks = page.get_translatable_blocks()

            for i, block in enumerate(translatable_blocks):
                # Calculate length constraints
                max_chars = calculate_max_chars(
                    block.bbox,
                    block.font_name,
                    block.font_size,
                    expansion_ratio,
                )

                min_chars = calculate_min_chars(
                    block.bbox,
                    block.font_name,
                    block.font_size,
                )

                # Get context
                context_before = ""
                context_after = ""

                if i > 0:
                    context_before = translatable_blocks[i - 1].text[
                        -self.context_chars :
                    ]

                if i < len(translatable_blocks) - 1:
                    context_after = translatable_blocks[i + 1].text[
                        : self.context_chars
                    ]

                # Extract glossary terms
                glossary_terms = self.glossary_manager.extract_terms(
                    block.text,
                    doc.language_source or "en",
                    doc.language_target,
                )

                # Create translation unit
                unit = TranslationUnit(
                    id=block.id,
                    source_text=block.text,
                    context_before=context_before,
                    context_after=context_after,
                    max_chars=max_chars,
                    min_chars=min_chars,
                    glossary_terms=glossary_terms,
                    preserve_formatting=block.block_type.value == "table_cell",
                    source_lang=doc.language_source or "en",
                    target_lang=doc.language_target,
                    block_id=block.id,
                    page_num=block.page_num,
                )

                # Store expected expansion ratio
                block.expected_expansion_ratio = expansion_ratio

                units.append(unit)

        return units

    def _apply_translations(
        self,
        doc: Document,
        units: List[TranslationUnit],
        results: List[Any],
    ) -> Document:
        """Apply translation results to document."""
        # Create lookup dict
        results_by_id = {result.unit_id: result for result in results}

        # Apply to blocks
        for page in doc.pages:
            for block in page.text_blocks:
                if block.id in results_by_id:
                    result = results_by_id[block.id]
                    block.translated_text = result.translated_text

                    # Calculate length ratio
                    if block.text:
                        block.translation_length_ratio = (
                            len(result.translated_text) / len(block.text)
                        )

        return doc
