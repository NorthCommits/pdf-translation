"""OpenAI GPT-4o translator with retry logic."""

import asyncio
import os
import time
from typing import Any, Dict

from openai import AsyncOpenAI
from tenacity import (
    retry,
    stop_after_attempt,
    wait_exponential,
    retry_if_exception_type,
)

from ..models.translation_unit import TranslationResult, TranslationUnit
from .prompt_builder import PromptBuilder


class OpenAITranslator:
    """OpenAI GPT-4o translator with async support and retry logic."""

    def __init__(self, config: Dict[str, Any], prompt_builder: PromptBuilder):
        """
        Initialize OpenAI translator.

        Args:
            config: OpenAI configuration
            prompt_builder: Prompt builder instance
        """
        self.config = config
        self.prompt_builder = prompt_builder

        # Get API key from environment
        api_key = os.getenv(config.get("api_key_env", "OPENAI_API_KEY"))
        if not api_key:
            raise ValueError(
                f"API key not found in environment variable: "
                f"{config.get('api_key_env', 'OPENAI_API_KEY')}"
            )

        # Initialize async client
        self.client = AsyncOpenAI(api_key=api_key)

        self.model = config.get("model", "gpt-4o")
        self.temperature = config.get("temperature", 0.3)
        self.max_tokens = config.get("max_tokens", 2000)
        self.timeout = config.get("timeout", 60)
        self.retry_attempts = config.get("retry_attempts", 3)

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=10),
        retry=retry_if_exception_type((Exception,)),
    )
    async def translate(
        self,
        unit: TranslationUnit,
        glossary_text: str = "None",
    ) -> TranslationResult:
        """
        Translate a translation unit.

        Args:
            unit: Translation unit to translate
            glossary_text: Formatted glossary terms

        Returns:
            Translation result with metadata
        """
        start_time = time.time()

        # Build prompts
        system_prompt = self.prompt_builder.build_system_prompt()
        user_prompt = self.prompt_builder.build_user_prompt(unit, glossary_text)

        try:
            # Call OpenAI API
            response = await self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                temperature=self.temperature,
                max_tokens=self.max_tokens,
                timeout=self.timeout,
            )

            # Extract translation
            translated_text = response.choices[0].message.content.strip()

            # Calculate processing time
            processing_time = (time.time() - start_time) * 1000  # ms

            # Check for warnings
            warnings = []
            if unit.max_chars and len(translated_text) > unit.max_chars * 1.1:
                warnings.append(
                    f"Exceeded max_chars by {len(translated_text) - unit.max_chars} "
                    f"({((len(translated_text) / unit.max_chars) - 1) * 100:.1f}%)"
                )

            # Create result
            result = TranslationResult(
                unit_id=unit.id,
                translated_text=translated_text,
                actual_length=len(translated_text),
                tokens_used=response.usage.total_tokens,
                confidence_score=1.0,  # Could use logprobs if available
                warnings=warnings,
                model=self.model,
                temperature=self.temperature,
                processing_time_ms=processing_time,
            )

            return result

        except Exception as e:
            # Log error and re-raise for retry
            print(f"Translation error for unit {unit.id}: {e}")
            raise

    async def translate_batch(
        self,
        units: list[TranslationUnit],
        glossary_texts: list[str],
    ) -> list[TranslationResult]:
        """
        Translate multiple units in parallel.

        Args:
            units: List of translation units
            glossary_texts: List of formatted glossary texts (same length as units)

        Returns:
            List of translation results
        """
        # Create tasks
        tasks = [
            self.translate(unit, glossary_text)
            for unit, glossary_text in zip(units, glossary_texts)
        ]

        # Execute in parallel
        results = await asyncio.gather(*tasks, return_exceptions=True)

        # Handle exceptions
        final_results = []
        for i, result in enumerate(results):
            if isinstance(result, Exception):
                # Create error result
                error_result = TranslationResult(
                    unit_id=units[i].id,
                    translated_text=units[i].source_text,  # Fallback to source
                    actual_length=len(units[i].source_text),
                    tokens_used=0,
                    confidence_score=0.0,
                    warnings=[f"Translation failed: {str(result)}"],
                )
                final_results.append(error_result)
            else:
                final_results.append(result)

        return final_results
