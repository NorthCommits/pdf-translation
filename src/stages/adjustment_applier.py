"""Adjustment applier for feedback loop."""

from copy import deepcopy
from typing import Any, Dict, List

from .feedback import Adjustment


class AdjustmentApplier:
    """Applies adjustments to configuration and document."""

    def __init__(self, base_config: Dict[str, Any]):
        """
        Initialize adjustment applier.

        Args:
            base_config: Base configuration to modify
        """
        self.base_config = base_config
        self.applied_adjustments: List[Adjustment] = []

    def apply_adjustments(
        self, adjustments: List[Adjustment], current_config: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Apply list of adjustments to configuration.

        Args:
            adjustments: List of adjustments to apply
            current_config: Current configuration

        Returns:
            Modified configuration
        """
        # Deep copy to avoid modifying original
        new_config = deepcopy(current_config)

        for adjustment in adjustments:
            if adjustment.type == "prompt":
                self._apply_prompt_adjustment(adjustment, new_config)
            elif adjustment.type == "config":
                self._apply_config_adjustment(adjustment, new_config)
            elif adjustment.type == "selective_retranslation":
                # This is handled at document level, not config level
                pass

            self.applied_adjustments.append(adjustment)

        return new_config

    def _apply_prompt_adjustment(
        self, adjustment: Adjustment, config: Dict[str, Any]
    ) -> None:
        """Apply prompt-related adjustments."""
        if adjustment.target == "conciseness_level":
            # Set conciseness level in translation config
            if "translation" not in config:
                config["translation"] = {}
            if "prompt_adjustments" not in config["translation"]:
                config["translation"]["prompt_adjustments"] = {}

            config["translation"]["prompt_adjustments"]["conciseness_level"] = (
                adjustment.action
            )

        elif adjustment.target == "translation_mode":
            # Enable special translation modes (e.g., table mode)
            if adjustment.action == "enable_table_mode":
                if "translation" not in config:
                    config["translation"] = {}
                config["translation"]["table_mode"] = True

    def _apply_config_adjustment(
        self, adjustment: Adjustment, config: Dict[str, Any]
    ) -> None:
        """Apply configuration value adjustments."""
        if adjustment.action == "reduce_length_multiplier":
            self._set_nested_value(
                config, adjustment.target, adjustment.new_value
            )

        elif adjustment.action == "increase_length_multiplier":
            self._set_nested_value(
                config, adjustment.target, adjustment.new_value
            )

        elif adjustment.action == "adjust_expansion_ratio":
            # Update language expansion ratio based on actual observations
            self._set_nested_value(
                config, adjustment.target, adjustment.new_value
            )

        elif adjustment.action == "update_expansion_ratio":
            # Same as adjust_expansion_ratio
            self._set_nested_value(
                config, adjustment.target, adjustment.new_value
            )

    def _set_nested_value(
        self, config: Dict[str, Any], path: str, value: Any
    ) -> None:
        """
        Set value in nested dictionary using dot notation.

        Args:
            config: Configuration dictionary
            path: Dot-separated path (e.g., "translation.length_constraints.base_multiplier")
            value: Value to set
        """
        keys = path.split(".")
        current = config

        # Navigate to parent dict
        for key in keys[:-1]:
            if key not in current:
                current[key] = {}
            current = current[key]

        # Set value
        current[keys[-1]] = value

    def get_applied_summary(self) -> str:
        """Get summary of applied adjustments."""
        if not self.applied_adjustments:
            return "No adjustments applied"

        summary_parts = []
        for adj in self.applied_adjustments:
            summary_parts.append(f"[{adj.type}] {adj.action}")

        return "\n".join(summary_parts)
