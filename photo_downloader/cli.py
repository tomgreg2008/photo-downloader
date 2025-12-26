#!/usr/bin/env python3
"""
Photo Downloader - Main CLI entry point.

Search, download, and resize photos from multiple sources.

Usage:
    python main.py --site unsplash --subject "cat running" --size 800x600 --number 5
    python main.py -s pexels -q "sunset beach" -z 1920x1080 -n 10 --fit crop
    python main.py --status  # Show provider status
"""

import argparse
import sys
from pathlib import Path

# Load .env file automatically
from dotenv import load_dotenv
load_dotenv()

from .search import PhotoSearcher, format_results_text
from .download import PhotoDownloader
from .resize import ImageResizer, parse_size
from .providers import (
    AuthenticationError,
    RateLimitError,
    SearchError,
    list_all_providers,
)


def print_banner():
    """Print the application banner."""
    print("=" * 50)
    print("  Photo Downloader")
    print("  Search, download, and resize photos")
    print("=" * 50)
    print()


def print_status():
    """Print provider status."""
    searcher = PhotoSearcher()
    status = searcher.get_status()

    print("Provider Status")
    print("-" * 40)

    if status["available_providers"]:
        print(f"\nConfigured ({len(status['available_providers'])}):")
        for name in status["available_providers"]:
            print(f"  + {name}")

    if status["unavailable_providers"]:
        print(f"\nNot Configured ({len(status['unavailable_providers'])}):")
        for name, msg in status["unavailable_providers"].items():
            print(f"  - {name}")
            print(f"      {msg}")

    if not status["available_providers"]:
        print("\nNo providers configured! Set environment variables to enable.")

    print()


def handle_insufficient_results(found: int, requested: int, query: str, provider: str) -> str:
    """
    Handle case when fewer results are found than requested.

    Returns: "proceed", "cancel", or "modify"
    """
    print(f"\nFound only {found} photos matching \"{query}\" on {provider} (requested: {requested})")
    print()
    print("What would you like to do?")
    print("  1. Download the available photos")
    print("  2. Cancel")
    print()

    while True:
        choice = input("Enter choice (1-2): ").strip()
        if choice == "1":
            return "proceed"
        elif choice == "2":
            return "cancel"
        else:
            print("Invalid choice. Please enter 1 or 2.")


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="Search, download, and resize photos from multiple sources.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  %(prog)s -s unsplash -q "cat playing" -z 800x600 -n 5
  %(prog)s --site pexels --subject "sunset" --size 1920x1080 --number 10
  %(prog)s -s google -q "mountain landscape" -z 1200x800 -n 3 --output ./photos
  %(prog)s --status
        """
    )

    # Required arguments
    parser.add_argument(
        "-s", "--site",
        choices=list_all_providers(),
        help="Photo source: " + ", ".join(list_all_providers())
    )
    parser.add_argument(
        "-q", "--subject", "--query",
        dest="subject",
        help="Search query (e.g., 'cat running in field')"
    )
    parser.add_argument(
        "-z", "--size",
        help="Target dimensions WIDTHxHEIGHT (e.g., 800x600, 1920x1080)"
    )
    parser.add_argument(
        "-n", "--number",
        type=int,
        default=5,
        help="Number of photos to download (default: 5)"
    )

    # Optional arguments
    parser.add_argument(
        "-f", "--fit",
        choices=["crop", "fit", "stretch"],
        default="crop",
        help="Resize mode: crop (default), fit, or stretch"
    )
    parser.add_argument(
        "-o", "--output",
        default="./images",
        help="Output directory (default: ./images)"
    )
    parser.add_argument(
        "--no-resize",
        action="store_true",
        help="Download without resizing"
    )
    parser.add_argument(
        "--no-credits",
        action="store_true",
        help="Skip generating credits.txt"
    )
    parser.add_argument(
        "--status",
        action="store_true",
        help="Show provider status and exit"
    )
    parser.add_argument(
        "--search-only",
        action="store_true",
        help="Search and show results without downloading"
    )
    parser.add_argument(
        "--quiet",
        action="store_true",
        help="Minimal output"
    )

    args = parser.parse_args()

    # Handle status command
    if args.status:
        print_status()
        return 0

    # Validate required arguments
    if not args.site or not args.subject:
        if not args.quiet:
            print_banner()
            print_status()
        parser.print_help()
        return 1

    # Validate size if resizing
    if not args.no_resize:
        if not args.size:
            print("Error: --size is required (or use --no-resize)", file=sys.stderr)
            return 1
        try:
            width, height = parse_size(args.size)
        except ValueError as e:
            print(f"Error: {e}", file=sys.stderr)
            return 1

    if not args.quiet:
        print_banner()

    # Search
    try:
        if not args.quiet:
            print(f"Searching {args.site} for \"{args.subject}\"...")

        searcher = PhotoSearcher()
        results = searcher.search(args.subject, args.site, args.number)

        if not args.quiet:
            print(f"Found {len(results.photos)} photos (total available: {results.total_available})")
            print()

    except AuthenticationError as e:
        print(f"Authentication Error: {e}", file=sys.stderr)
        return 1
    except RateLimitError as e:
        print(f"Rate Limit Error: {e}", file=sys.stderr)
        return 1
    except SearchError as e:
        print(f"Search Error: {e}", file=sys.stderr)
        return 1
    except KeyError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1

    # Handle no results
    if not results.photos:
        print(f"No photos found for \"{args.subject}\" on {args.site}")
        return 1

    # Search only mode
    if args.search_only:
        print(format_results_text(results))
        return 0

    # Handle insufficient results
    if len(results.photos) < args.number:
        action = handle_insufficient_results(
            len(results.photos), args.number, args.subject, args.site
        )
        if action == "cancel":
            print("Cancelled.")
            return 0

    # Download
    if not args.quiet:
        print(f"Downloading to {args.output}/...")
        print()

    downloader = PhotoDownloader()
    download_results = downloader.download(
        photos=results.photos,
        provider_name=args.site,
        query=args.subject,
        output_dir=args.output,
        generate_credits_file=not args.no_credits,
        verbose=not args.quiet
    )

    if download_results["total_failed"] > 0:
        print(f"\nWarning: {download_results['total_failed']} downloads failed")
        for idx, error in download_results["failed"]:
            print(f"  - Image {idx}: {error}")

    # Resize
    if not args.no_resize and download_results["downloaded"]:
        if not args.quiet:
            print()
            print(f"Resizing to {args.size} ({args.fit} mode)...")
            print()

        resizer = ImageResizer.from_size_string(args.size, args.fit)
        resize_results = resizer.resize_all(
            download_results["downloaded"],
            in_place=True,
            verbose=not args.quiet
        )

        if resize_results["total_failed"] > 0:
            print(f"\nWarning: {resize_results['total_failed']} resize operations failed")

    # Summary
    if not args.quiet:
        print()
        print("=" * 50)
        print(f"Complete! {download_results['total_downloaded']} photos saved to {args.output}/")
        if not args.no_resize:
            print(f"Resized to: {args.size} ({args.fit})")
        if not args.no_credits:
            print(f"Credits: {args.output}/credits.txt")
        print("=" * 50)

    return 0


if __name__ == "__main__":
    sys.exit(main())
