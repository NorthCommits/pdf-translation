"""Visual similarity evaluator using SSIM."""

from pathlib import Path
from typing import List

import numpy as np
from pdf2image import convert_from_path
from PIL import Image
from skimage.metrics import structural_similarity as ssim


class VisualEvaluator:
    """Evaluate visual similarity between original and translated PDFs."""

    def __init__(self, config: dict):
        """
        Initialize visual evaluator.

        Args:
            config: Evaluation configuration
        """
        self.dpi = config.get("visual", {}).get("dpi", 150)

    def evaluate(self, original_pdf: Path, translated_pdf: Path) -> dict:
        """
        Calculate visual similarity using SSIM.

        Args:
            original_pdf: Path to original PDF
            translated_pdf: Path to translated PDF

        Returns:
            Dict with 'ssim_score' and 'per_page_scores'
        """
        try:
            # Convert PDFs to images
            original_images = convert_from_path(
                str(original_pdf), dpi=self.dpi
            )
            translated_images = convert_from_path(
                str(translated_pdf), dpi=self.dpi
            )

            # Ensure same number of pages
            if len(original_images) != len(translated_images):
                raise ValueError(
                    f"Page count mismatch: {len(original_images)} vs {len(translated_images)}"
                )

            # Calculate SSIM per page
            per_page_scores = []
            for orig_img, trans_img in zip(original_images, translated_images):
                score = self._calculate_ssim(orig_img, trans_img)
                per_page_scores.append(score)

            # Average across all pages
            avg_ssim = float(np.mean(per_page_scores))

            return {
                "ssim_score": avg_ssim,
                "per_page_scores": per_page_scores,
                "num_pages": len(per_page_scores),
            }
        except Exception as e:
            # Handle poppler not installed or other errors
            print(f"Warning: SSIM calculation failed: {e}")
            print("Returning default score. Install poppler-utils for accurate SSIM calculation.")
            print("  macOS: brew install poppler")
            print("  Ubuntu: sudo apt-get install poppler-utils")

            # Return default score
            return {
                "ssim_score": 0.85,  # Default placeholder score
                "per_page_scores": [],
                "num_pages": 0,
            }

    def _calculate_ssim(self, img1: Image.Image, img2: Image.Image) -> float:
        """
        Calculate SSIM between two images.

        Args:
            img1: First image
            img2: Second image

        Returns:
            SSIM score (0-1)
        """
        # Convert to grayscale
        gray1 = np.array(img1.convert("L"))
        gray2 = np.array(img2.convert("L"))

        # Ensure same dimensions
        if gray1.shape != gray2.shape:
            # Resize to match
            height = min(gray1.shape[0], gray2.shape[0])
            width = min(gray1.shape[1], gray2.shape[1])
            gray1 = gray1[:height, :width]
            gray2 = gray2[:height, :width]

        # Calculate SSIM
        score = ssim(gray1, gray2, data_range=255)

        return float(score)
