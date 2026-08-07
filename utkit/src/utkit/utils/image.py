from pathlib import Path

import imagehash
import numpy as np
from PIL import Image, UnidentifiedImageError

DEFAULT_IMAGE_EXTENSIONS = {
    ".png",
    ".jpg",
    ".jpeg",
    ".bmp",
    ".gif",
    ".tiff",
    ".webp",
}


def get_valid_images(
    folder_path: str | Path,
    extensions: list[str] | None = None,
    min_dimension: int = 80,
    min_area: int = 10_000,
    max_aspect_ratio: float = 8.0,
    min_aspect_ratio: float = 0.125,
    max_transparency: float = 0.8,
    min_entropy: float = 2.0,
    min_colors: int = 8,
) -> list[Path]:
    """
    Scan a directory and return only valid images.

    Args:
        folder_path: Directory to scan for images.
        extensions: Additional image extensions to include, combined with the
            default set. Extensions may be passed with or without a leading dot
            (e.g. "png" or ".png").
        min_dimension: Minimum width/height in pixels to keep an image.
        min_area: Minimum width * height to keep an image.
        max_aspect_ratio: Maximum width/height ratio to keep an image.
        min_aspect_ratio: Minimum width/height ratio to keep an image.
        max_transparency: Maximum fraction of near-transparent pixels allowed
            for RGBA images.
        min_entropy: Minimum entropy to keep an image (filters simple images).
        min_colors: Minimum number of distinct colors to keep an image.
    """

    folder_path = Path(folder_path)
    valid_images = []
    processed_hashes = set()
    image_extensions = set(DEFAULT_IMAGE_EXTENSIONS) | set(extensions or [])

    for image_path in folder_path.iterdir():
        if not image_path.is_file():
            continue
        if image_path.suffix.lower() not in image_extensions:
            continue

        try:
            with Image.open(image_path) as image:
                width, height = image.size

                # -------------------------------------------------
                # 1. Ignore tiny images (icons, emojis)
                # -------------------------------------------------
                if width < min_dimension or height < min_dimension:
                    continue
                if width * height < min_area:
                    continue

                # -------------------------------------------------
                # 2. Ignore extreme aspect ratio
                # -------------------------------------------------
                ratio = width / height
                if ratio > max_aspect_ratio or ratio < min_aspect_ratio:
                    continue

                # -------------------------------------------------
                # 3. Ignore transparent PNG icons
                # -------------------------------------------------
                if image.mode == "RGBA":
                    alpha = np.array(image.getchannel("A"))
                    if np.mean(alpha < 20) > max_transparency:
                        continue

                # -------------------------------------------------
                # 4. Ignore simple images
                # -------------------------------------------------
                if image.convert("L").entropy() < min_entropy:
                    continue

                # -------------------------------------------------
                # 5. Ignore images with very few colors
                # -------------------------------------------------
                colors = image.convert("RGB").getcolors(maxcolors=1_000_000)
                if colors is not None and len(colors) < min_colors:
                    continue

                # -------------------------------------------------
                # 6. Ignore duplicate images
                # -------------------------------------------------
                try:
                    current_hash = imagehash.phash(image)
                except (ValueError, TypeError, OSError):
                    continue

                if current_hash in processed_hashes:
                    continue

                processed_hashes.add(current_hash)
                valid_images.append(image_path)

        except (UnidentifiedImageError, OSError, ValueError):
            continue

    return valid_images