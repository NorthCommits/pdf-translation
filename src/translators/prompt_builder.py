"""Dynamic prompt builder for translation with constraints."""

from pathlib import Path
from typing import Dict, List, Optional

import yaml

from ..models.translation_unit import TranslationUnit


class PromptBuilder:
    """Builds dynamic translation prompts with context and constraints."""

    def __init__(self, prompts_config_path: Path):
        """
        Initialize prompt builder.

        Args:
            prompts_config_path: Path to prompts.yaml configuration
        """
        self.config_path = prompts_config_path
        self.config = self._load_config()

        self.system_prompts = self.config.get("system_prompts", {})
        self.user_prompts = self.config.get("user_prompts", {})
        self.constraint_templates = self.config.get("constraint_templates", {})
        self.language_specific = self.config.get("language_specific", {})

        # Constraint modifiers (added dynamically via feedback)
        self.active_constraints: List[str] = []

    def _load_config(self) -> Dict:
        """Load prompts configuration from YAML."""
        if not self.config_path.exists():
            return {}

        with open(self.config_path, "r") as f:
            return yaml.safe_load(f)

    def build_system_prompt(self) -> str:
        """
        Build system prompt for translation.

        Returns:
            System prompt text
        """
        return self.system_prompts.get("base", "You are a professional translator.")

    def build_user_prompt(
        self,
        unit: TranslationUnit,
        glossary_text: str = "None",
    ) -> str:
        """
        Build user prompt for translation unit.

        Args:
            unit: Translation unit with text and constraints
            glossary_text: Formatted glossary terms

        Returns:
            Complete user prompt
        """
        # Get base template
        base_template = self.user_prompts.get("base_translation", "")

        # Build dynamic constraints
        dynamic_constraints = self._build_dynamic_constraints(unit)

        # Format base prompt
        prompt = base_template.format(
            source_lang=unit.source_lang or "auto",
            target_lang=unit.target_lang,
            context_before=unit.context_before[:200] if unit.context_before else "",
            source_text=unit.source_text,
            context_after=unit.context_after[:200] if unit.context_after else "",
            min_chars=unit.min_chars or 0,
            max_chars=unit.max_chars or 99999,
            original_chars=len(unit.source_text),
            glossary_terms=glossary_text,
            dynamic_constraints=dynamic_constraints,
        )

        return prompt

    def _build_dynamic_constraints(self, unit: TranslationUnit) -> str:
        """
        Build dynamic constraint text based on active constraints.

        Args:
            unit: Translation unit

        Returns:
            Combined constraint text
        """
        constraints = []

        # Add active constraints (from feedback loop)
        for constraint_name in self.active_constraints:
            template = self.constraint_templates.get(constraint_name, "")
            if template:
                # Format template with unit data
                formatted = self._format_constraint(template, unit)
                constraints.append(formatted)

        # Add table mode if applicable
        if unit.table_context and unit.table_context.is_table_cell:
            table_template = self.constraint_templates.get("table_mode", "")
            if table_template:
                constraints.append(table_template)

        # Add language-specific notes
        if unit.target_lang in self.language_specific:
            lang_addition = self.language_specific[unit.target_lang].get("addition", "")
            if lang_addition:
                constraints.append(lang_addition)

        return "\n".join(constraints)

    def _format_constraint(
        self, template: str, unit: TranslationUnit
    ) -> str:
        """
        Format constraint template with unit data.

        Args:
            template: Constraint template string
            unit: Translation unit

        Returns:
            Formatted constraint text
        """
        try:
            return template.format(
                max_chars=unit.max_chars or 99999,
                min_chars=unit.min_chars or 0,
                original_chars=len(unit.source_text),
                target_chars=unit.max_chars or 99999,
                previous_chars=len(unit.source_text),  # Placeholder
                available_chars=unit.max_chars or 99999,
            )
        except KeyError:
            # If template has placeholders we don't have, return as-is
            return template

    def add_constraint(self, constraint_name: str) -> None:
        """
        Add constraint to active constraints.

        Args:
            constraint_name: Name of constraint (e.g., 'level_3_aggressive')
        """
        if constraint_name not in self.active_constraints:
            self.active_constraints.append(constraint_name)

    def remove_constraint(self, constraint_name: str) -> None:
        """
        Remove constraint from active constraints.

        Args:
            constraint_name: Name of constraint to remove
        """
        if constraint_name in self.active_constraints:
            self.active_constraints.remove(constraint_name)

    def clear_constraints(self) -> None:
        """Clear all active constraints."""
        self.active_constraints = []

    def set_shrinking_level(self, avg_shrinking_pct: float) -> None:
        """
        Set conciseness level based on shrinking percentage.

        Args:
            avg_shrinking_pct: Average shrinking percentage from previous iteration
        """
        # Clear previous level constraints
        level_constraints = [
            "level_1_minor",
            "level_2_moderate",
            "level_3_aggressive",
            "level_4_critical",
        ]
        for level in level_constraints:
            self.remove_constraint(level)

        # Add appropriate level
        if avg_shrinking_pct < 15:
            self.add_constraint("level_1_minor")
        elif avg_shrinking_pct < 25:
            self.add_constraint("level_2_moderate")
        elif avg_shrinking_pct < 35:
            self.add_constraint("level_3_aggressive")
        else:
            self.add_constraint("level_4_critical")
