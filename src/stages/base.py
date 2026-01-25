"""Base stage interface for pipeline stages."""

import logging
from abc import ABC, abstractmethod
from typing import Any, Dict

from ..storage.database import Storage


class BaseStage(ABC):
    """Abstract base class for pipeline stages."""

    def __init__(self, config: Dict[str, Any], storage: Storage):
        """
        Initialize stage with configuration and storage.

        Args:
            config: Stage-specific configuration
            storage: Storage manager for checkpoints and metrics
        """
        self.config = config
        self.storage = storage
        self.logger = logging.getLogger(self.__class__.__name__)

    @abstractmethod
    async def execute(self, input_data: Any) -> Any:
        """
        Execute stage logic.

        Args:
            input_data: Input data for this stage

        Returns:
            Output data for next stage
        """
        pass

    @abstractmethod
    def validate_input(self, input_data: Any) -> bool:
        """
        Validate input data.

        Args:
            input_data: Input to validate

        Returns:
            True if valid, False otherwise
        """
        pass

    def save_checkpoint(self, job_id: str, data: Any) -> None:
        """
        Save stage checkpoint for resumability.

        Args:
            job_id: Job identifier
            data: Data to checkpoint
        """
        stage_name = self.__class__.__name__
        self.storage.save_checkpoint(job_id, stage_name, data)
        self.logger.info(f"Saved checkpoint for job {job_id}")

    def load_checkpoint(self, job_id: str) -> Any:
        """
        Load stage checkpoint.

        Args:
            job_id: Job identifier

        Returns:
            Checkpointed data or None
        """
        stage_name = self.__class__.__name__
        return self.storage.load_checkpoint(job_id, stage_name)
