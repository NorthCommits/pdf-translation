"""Language expansion ratios and conciseness level management."""

from pathlib import Path
from typing import Dict, Optional, Tuple

import yaml


class LanguageManager:
    """Manages language expansion ratios and conciseness settings."""

    def __init__(self, config_path: Path):
        """
        Initialize language manager.

        Args:
            config_path: Path to languages.yaml configuration
        """
        self.config_path = config_path
        self.config = self._load_config()

        self.expansion_ratios = self.config.get("expansion_ratios", {})
        self.conciseness_levels = self.config.get("conciseness_levels", {})
        self.language_guidelines = self.config.get("language_guidelines", {})

    def _load_config(self) -> Dict:
        """Load language configuration from YAML."""
        if not self.config_path.exists():
            return {}

        with open(self.config_path, "r") as f:
            return yaml.safe_load(f)

    def get_expansion_ratio(
        self, source_lang: str, target_lang: str
    ) -> float:
        """
        Get expansion ratio for language pair.

        Args:
            source_lang: Source language code (e.g., 'en')
            target_lang: Target language code (e.g., 'es')

        Returns:
            Expansion ratio (e.g., 1.25 for 25% expansion)
        """
        lang_pair = f"{source_lang}_{target_lang}"
        return self.expansion_ratios.get(lang_pair, 1.0)

    def get_conciseness_level(
        self, expansion_ratio: float
    ) -> Tuple[str, Dict]:
        """
        Determine conciseness level based on expansion ratio.

        Args:
            expansion_ratio: Expected expansion ratio

        Returns:
            Tuple of (level_name, level_config)
        """
        # Map expansion ratio to conciseness level
        if expansion_ratio < 1.15:
            level = "minor"
        elif expansion_ratio < 1.25:
            level = "moderate"
        elif expansion_ratio < 1.35:
            level = "aggressive"
        else:
            level = "critical"

        level_config = self.conciseness_levels.get(level, {})
        return level, level_config

    def get_conciseness_prompt(self, expansion_ratio: float) -> str:
        """
        Get conciseness prompt for given expansion ratio.

        Args:
            expansion_ratio: Expected expansion ratio

        Returns:
            Conciseness prompt text
        """
        level_name, level_config = self.get_conciseness_level(expansion_ratio)
        return level_config.get("prompt", "")

    def get_length_multiplier_adjustment(
        self, expansion_ratio: float
    ) -> float:
        """
        Get length multiplier adjustment for expansion ratio.

        Args:
            expansion_ratio: Expected expansion ratio

        Returns:
            Multiplier adjustment factor
        """
        level_name, level_config = self.get_conciseness_level(expansion_ratio)
        return level_config.get("length_multiplier_adjustment", 1.0)

    def get_language_guidelines(self, lang_code: str) -> Optional[Dict]:
        """
        Get language-specific translation guidelines.

        Args:
            lang_code: Language code (e.g., 'es', 'de')

        Returns:
            Guidelines dict or None
        """
        return self.language_guidelines.get(lang_code)

    def get_language_note(self, lang_code: str) -> str:
        """
        Get language-specific note for prompts.

        Args:
            lang_code: Language code

        Returns:
            Language note or empty string
        """
        guidelines = self.get_language_guidelines(lang_code)
        if guidelines:
            return guidelines.get("notes", "")
        return ""
