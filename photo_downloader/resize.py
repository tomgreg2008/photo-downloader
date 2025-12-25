"""
Image resizing module.

Resizes images to exact dimensions using different fit modes.
"""

from pathlib import Path
from typing import Tuple, Optional, List
from enum import Enum

from PIL import Image, ImageOps


class FitMode(Enum):
    """Image resize fit modes."""
    CROP = "crop"       # Scale to cover, center crop excess
    FIT = "fit"         # Scale to fit within bounds (may have letterbox)
    STRETCH = "stretch" # Force exact dimensions (distorts image)


def parse_size(size_str: str) -> Tuple[int, int]:
    """
    Parse a size string like "800x600" into (width, height).

    Args:
        size_str: Size in format "WIDTHxHEIGHT" (e.g., "800x600", "1920x1080")

    Returns:
        Tuple of (width, height)

    Raises:
        ValueError: If format is invalid
    """
    try:
        parts = size_str.lower().split("x")
        if len(parts) != 2:
            raise ValueError()
        width = int(parts[0])
        height = int(parts[1])
        if width <= 0 or height <= 0:
            raise ValueError()
        return width, height
    except (ValueError, IndexError):
        raise ValueError(
            f"Invalid size format: '{size_str}'. Use WIDTHxHEIGHT (e.g., 800x600)"
        )


def resize_image(
    input_path: Path,
    output_path: Optional[Path],
    width: int,
    height: int,
    fit: FitMode = FitMode.CROP,
    quality: int = 95
) -> Path:
    """
    Resize an image to exact dimensions.

    Args:
        input_path: Path to input image
        output_path: Path to save resized image (None = overwrite input)
        width: Target width in pixels
        height: Target height in pixels
        fit: How to handle aspect ratio differences
        quality: JPEG quality (1-100)

    Returns:
        Path to the resized image

    Raises:
        FileNotFoundError: If input file doesn't exist
        IOError: If image processing fails
    """
    input_path = Path(input_path)
    if not input_path.exists():
        raise FileNotFoundError(f"Image not found: {input_path}")

    output_path = Path(output_path) if output_path else input_path

    with Image.open(input_path) as img:
        # Convert to RGB if necessary (for JPEG output)
        if img.mode in ("RGBA", "P"):
            img = img.convert("RGB")

        if fit == FitMode.CROP:
            # Scale to cover dimensions, then center crop
            resized = ImageOps.fit(
                img,
                (width, height),
                method=Image.Resampling.LANCZOS,
                centering=(0.5, 0.5)
            )

        elif fit == FitMode.FIT:
            # Scale to fit within bounds, maintaining aspect ratio
            img.thumbnail((width, height), Image.Resampling.LANCZOS)
            # Create new image with exact dimensions and paste centered
            resized = Image.new("RGB", (width, height), (255, 255, 255))
            paste_x = (width - img.width) // 2
            paste_y = (height - img.height) // 2
            resized.paste(img, (paste_x, paste_y))

        elif fit == FitMode.STRETCH:
            # Force exact dimensions (may distort)
            resized = img.resize((width, height), Image.Resampling.LANCZOS)

        else:
            raise ValueError(f"Unknown fit mode: {fit}")

        # Save with appropriate format
        save_kwargs = {"quality": quality}
        if output_path.suffix.lower() in (".jpg", ".jpeg"):
            save_kwargs["optimize"] = True

        resized.save(output_path, **save_kwargs)

    return output_path


def resize_images(
    image_paths: List[Path],
    width: int,
    height: int,
    fit: FitMode = FitMode.CROP,
    quality: int = 95,
    in_place: bool = True,
    on_progress=None
) -> Tuple[List[Path], List[Tuple[Path, str]]]:
    """
    Resize multiple images.

    Args:
        image_paths: List of image paths to resize
        width: Target width
        height: Target height
        fit: Fit mode
        quality: JPEG quality
        in_place: If True, overwrite original files
        on_progress: Optional callback(index, total, path, status)

    Returns:
        Tuple of:
            - List of successfully resized paths
            - List of (path, error) for failures
    """
    resized = []
    failed = []

    for i, path in enumerate(image_paths, 1):
        if on_progress:
            on_progress(i, len(image_paths), path, "resizing")

        try:
            output = None if in_place else path.with_stem(f"{path.stem}_resized")
            result_path = resize_image(path, output, width, height, fit, quality)
            resized.append(result_path)

            if on_progress:
                on_progress(i, len(image_paths), path, "complete")

        except Exception as e:
            failed.append((path, str(e)))
            if on_progress:
                on_progress(i, len(image_paths), path, f"failed: {e}")

    return resized, failed


class ImageResizer:
    """
    High-level interface for image resizing.

    Usage:
        resizer = ImageResizer(width=800, height=600, fit="crop")
        results = resizer.resize_all(image_paths)
    """

    def __init__(
        self,
        width: int,
        height: int,
        fit: str = "crop",
        quality: int = 95
    ):
        """
        Initialize the resizer.

        Args:
            width: Target width in pixels
            height: Target height in pixels
            fit: Fit mode - "crop", "fit", or "stretch"
            quality: JPEG quality (1-100)
        """
        self.width = width
        self.height = height
        self.fit = FitMode(fit.lower())
        self.quality = quality

    @classmethod
    def from_size_string(cls, size: str, fit: str = "crop", quality: int = 95):
        """
        Create resizer from a size string like "800x600".

        Args:
            size: Size in format "WIDTHxHEIGHT"
            fit: Fit mode
            quality: JPEG quality
        """
        width, height = parse_size(size)
        return cls(width, height, fit, quality)

    def resize(self, image_path: Path, output_path: Optional[Path] = None) -> Path:
        """Resize a single image."""
        return resize_image(
            image_path,
            output_path,
            self.width,
            self.height,
            self.fit,
            self.quality
        )

    def resize_all(
        self,
        image_paths: List[Path],
        in_place: bool = True,
        verbose: bool = True
    ) -> dict:
        """
        Resize multiple images.

        Args:
            image_paths: List of image paths
            in_place: Overwrite original files
            verbose: Print progress

        Returns:
            Dict with resize results
        """
        def progress_callback(index, total, path, status):
            if verbose:
                if status == "resizing":
                    print(f"Resizing {index}/{total}: {path.name}...", end=" ", flush=True)
                elif status == "complete":
                    print("Done")
                else:
                    print(status)

        resized, failed = resize_images(
            image_paths,
            self.width,
            self.height,
            self.fit,
            self.quality,
            in_place,
            on_progress=progress_callback if verbose else None
        )

        return {
            "resized": resized,
            "failed": failed,
            "dimensions": f"{self.width}x{self.height}",
            "fit_mode": self.fit.value,
            "total_processed": len(resized),
            "total_failed": len(failed)
        }


# CLI support
if __name__ == "__main__":
    import argparse
    import sys

    parser = argparse.ArgumentParser(description="Resize images")
    parser.add_argument("images", nargs="+", help="Image files to resize")
    parser.add_argument("-s", "--size", required=True, help="Target size (WIDTHxHEIGHT)")
    parser.add_argument("-f", "--fit", default="crop", choices=["crop", "fit", "stretch"])
    parser.add_argument("-q", "--quality", type=int, default=95, help="JPEG quality")

    args = parser.parse_args()

    try:
        resizer = ImageResizer.from_size_string(args.size, args.fit, args.quality)
        paths = [Path(p) for p in args.images]
        results = resizer.resize_all(paths)

        print(f"\nResized {results['total_processed']} images to {results['dimensions']}")
        if results["failed"]:
            print(f"Failed: {results['total_failed']}")
            for path, error in results["failed"]:
                print(f"  - {path}: {error}")

    except ValueError as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)
