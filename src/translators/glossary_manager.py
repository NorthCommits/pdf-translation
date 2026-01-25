"""Glossary management for terminology consistency."""

import re
from pathlib import Path
from typing import Dict, List

import yaml


class GlossaryManager:
    """Manages terminology glossaries for translation consistency."""

    def __init__(self, config_path: Path):
        """
        Initialize glossary manager.

        Args:
            config_path: Path to glossary.yaml configuration
        """
        self.config_path = config_path
        self.config = self._load_config()

        self.global_terms = self.config.get("terms", {})
        self.glossaries = self.config.get("glossaries", {})

        # Build regex patterns for efficient matching
        self.patterns = self._build_patterns()

    def _load_config(self) -> Dict:
        """Load glossary configuration from YAML."""
        if not self.config_path.exists():
            return {"terms": {}, "glossaries": {}}

        with open(self.config_path, "r") as f:
            return yaml.safe_load(f)

    def _build_patterns(self) -> Dict[str, re.Pattern]:
        """Build regex patterns for term matching."""
        patterns = {}

        for term in self.global_terms.keys():
            # Match whole words only
            pattern = re.compile(r'\b' + re.escape(term) + r'\b', re.IGNORECASE)
            patterns[term] = pattern

        return patterns

    def extract_terms(
        self,
        text: str,
        source_lang: str = "en",
        target_lang: str = "es"
    ) -> Dict[str, str]:
        """
        Extract glossary terms from text.

        Args:
            text: Text to search for terms
            source_lang: Source language code
            target_lang: Target language code

        Returns:
            Dict of {source_term: target_translation}
        """
        found_terms = {}

        # Check global terms
        for term, pattern in self.patterns.items():
            if pattern.search(text):
                found_terms[term] = self.global_terms[term]

        # Check language-specific glossary
        lang_pair = f"{source_lang}_{target_lang}"
        if lang_pair in self.glossaries:
            lang_glossary = self.glossaries[lang_pair]

            for term, translation in lang_glossary.items():
                # Case-insensitive whole word match
                pattern = re.compile(r'\b' + re.escape(term) + r'\b', re.IGNORECASE)
                if pattern.search(text):
                    found_terms[term] = translation

        return found_terms

    def format_for_prompt(self, terms: Dict[str, str]) -> str:
        """
        Format terms for inclusion in translation prompt.

        Args:
            terms: Dict of {source_term: target_translation}

        Returns:
            Formatted string for prompt
        """
        if not terms:
            return "None"

        formatted = []
        for source, target in terms.items():
            formatted.append(f'"{source}" → "{target}"')

        return ", ".join(formatted)

    def add_term(
        self,
        source_term: str,
        target_term: str,
        source_lang: str = "en",
        target_lang: str = "es"
    ) -> None:
        """
        Add new term to glossary (runtime only, not persisted).

        Args:
            source_term: Source language term
            target_term: Target language term
            source_lang: Source language code
            target_lang: Target language code
        """
        lang_pair = f"{source_lang}_{target_lang}"

        if lang_pair not in self.glossaries:
            self.glossaries[lang_pair] = {}

        self.glossaries[lang_pair][source_term] = target_term

        # Update patterns
        pattern = re.compile(r'\b' + re.escape(source_term) + r'\b', re.IGNORECASE)
        self.patterns[source_term] = pattern
