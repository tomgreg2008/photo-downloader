"""
Photo download handler.

Downloads photos from URLs and saves them to disk with proper naming.
"""

import os
import re
import sys
from pathlib import Path
from typing import List, Optional, Tuple
from datetime import datetime

import requests

from .providers import PhotoResult, Attribution, get_provider


class DownloadError(Exception):
    """Raised when a download fails."""
    pass


def normalize_query(query: str, max_length: int = 30) -> str:
    """
    Normalize a search query for use in filenames.

    - Converts to lowercase
    - Replaces spaces with underscores
    - Removes special characters
    - Truncates to max_length
    """
    # Lowercase and replace spaces
    normalized = query.lower().replace(" ", "_")
    # Remove special characters (keep alphanumeric and underscores)
    normalized = re.sub(r"[^a-z0-9_]", "", normalized)
    # Remove multiple underscores
    normalized = re.sub(r"_+", "_", normalized)
    # Truncate
    return normalized[:max_length].rstrip("_")


def generate_filename(
    provider_name: str,
    query: str,
    index: int,
    extension: str = "jpg"
) -> str:
    """
    Generate a filename for a downloaded photo.

    Format: {provider}_{query}_{001}.{ext}
    Example: unsplash_cat_running_001.jpg
    """
    normalized_query = normalize_query(query)
    return f"{provider_name}_{normalized_query}_{index:03d}.{extension}"


def download_image(
    url: str,
    output_path: Path,
    timeout: int = 60,
    max_retries: int = 2
) -> Tuple[bool, Optional[str]]:
    """
    Download an image from a URL.

    Args:
        url: Image URL
        output_path: Path to save the image
        timeout: Request timeout in seconds
        max_retries: Number of retry attempts

    Returns:
        Tuple of (success: bool, error_message: Optional[str])
    """
    for attempt in range(max_retries + 1):
        try:
            response = requests.get(
                url,
                timeout=timeout,
                stream=True,
                headers={
                    "User-Agent": "PhotoDownloader/1.0"
                }
            )
            response.raise_for_status()

            # Write to file
            with open(output_path, "wb") as f:
                for chunk in response.iter_content(chunk_size=8192):
                    f.write(chunk)

            return True, None

        except requests.Timeout:
            if attempt < max_retries:
                continue
            return False, f"Timeout after {timeout}s"

        except requests.RequestException as e:
            if attempt < max_retries:
                continue
            return False, str(e)

        except IOError as e:
            return False, f"File write error: {e}"

    return False, "Max retries exceeded"


def download_photos(
    photos: List[PhotoResult],
    provider_name: str,
    query: str,
    output_dir: str = "./images",
    provider_instance=None,
    on_progress=None
) -> Tuple[List[Path], List[Tuple[int, str]]]:
    """
    Download multiple photos to a directory.

    Args:
        photos: List of PhotoResult objects to download
        provider_name: Name of the provider (for filenames)
        query: Search query (for filenames)
        output_dir: Directory to save images
        provider_instance: Optional provider instance for download URL tracking
        on_progress: Optional callback(index, total, filename, status)

    Returns:
        Tuple of:
            - List of successfully downloaded file paths
            - List of (index, error_message) for failed downloads
    """
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)

    downloaded = []
    failed = []

    for i, photo in enumerate(photos, 1):
        filename = generate_filename(provider_name, query, i)
        filepath = output_path / filename

        # Get the download URL (some providers need tracking)
        if provider_instance:
            url = provider_instance.get_download_url(photo)
        else:
            url = photo.download_url

        if on_progress:
            on_progress(i, len(photos), filename, "downloading")

        success, error = download_image(url, filepath)

        if success:
            downloaded.append(filepath)
            if on_progress:
                on_progress(i, len(photos), filename, "complete")
        else:
            failed.append((i, error))
            if on_progress:
                on_progress(i, len(photos), filename, f"failed: {error}")

    return downloaded, failed


def generate_credits(
    photos: List[PhotoResult],
    filenames: List[str],
    output_dir: str = "./images"
) -> Path:
    """
    Generate a credits.txt file with attribution information.

    Args:
        photos: List of PhotoResult objects
        filenames: List of corresponding filenames
        output_dir: Directory to save credits file

    Returns:
        Path to the generated credits file
    """
    output_path = Path(output_dir)
    credits_path = output_path / "credits.txt"

    lines = [
        "# Photo Credits",
        f"# Generated by Photo Downloader",
        f"# Date: {datetime.now().strftime('%Y-%m-%d %H:%M')}",
        "",
    ]

    for filename, photo in zip(filenames, photos):
        lines.append(filename)
        lines.append(photo.attribution.format_credits())
        lines.append("")

    with open(credits_path, "w") as f:
        f.write("\n".join(lines))

    return credits_path


class PhotoDownloader:
    """
    High-level interface for downloading photos.

    Usage:
        downloader = PhotoDownloader()
        results = downloader.download(
            photos=search_results.photos,
            provider_name="unsplash",
            query="cats",
            output_dir="./my_images"
        )
    """

    def __init__(self):
        self.last_downloaded = []
        self.last_failed = []

    def download(
        self,
        photos: List[PhotoResult],
        provider_name: str,
        query: str,
        output_dir: str = "./images",
        generate_credits_file: bool = True,
        verbose: bool = True
    ) -> dict:
        """
        Download photos and optionally generate credits.

        Args:
            photos: List of PhotoResult objects
            provider_name: Provider name for filenames
            query: Search query for filenames
            output_dir: Output directory
            generate_credits_file: Whether to create credits.txt
            verbose: Print progress to stdout

        Returns:
            Dict with download results
        """
        def progress_callback(index, total, filename, status):
            if verbose:
                if status == "downloading":
                    print(f"Downloading {index}/{total}: {filename}...", end=" ", flush=True)
                elif status == "complete":
                    print("Done")
                else:
                    print(status)

        # Get provider instance for download tracking
        try:
            provider = get_provider(provider_name)
        except KeyError:
            provider = None

        downloaded, failed = download_photos(
            photos=photos,
            provider_name=provider_name,
            query=query,
            output_dir=output_dir,
            provider_instance=provider,
            on_progress=progress_callback if verbose else None
        )

        self.last_downloaded = downloaded
        self.last_failed = failed

        # Generate credits file
        credits_path = None
        if generate_credits_file and downloaded:
            filenames = [p.name for p in downloaded]
            # Match photos to downloaded files
            downloaded_photos = [photos[i] for i in range(len(downloaded))]
            credits_path = generate_credits(downloaded_photos, filenames, output_dir)
            if verbose:
                print(f"Generated: {credits_path}")

        return {
            "downloaded": downloaded,
            "failed": failed,
            "credits_file": credits_path,
            "output_dir": output_dir,
            "total_requested": len(photos),
            "total_downloaded": len(downloaded),
            "total_failed": len(failed)
        }


# CLI support
if __name__ == "__main__":
    print("Download module - use main.py for CLI interface")
