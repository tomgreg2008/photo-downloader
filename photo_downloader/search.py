"""
Photo search orchestrator.

This module provides the main interface for searching photos across providers.
"""

import sys
from typing import Dict, Any, Optional

from .providers import (
    ProviderRegistry,
    get_provider,
    list_providers,
    list_all_providers,
    SearchResult,
    PhotoResult,
    ProviderError,
    AuthenticationError,
    RateLimitError,
    SearchError,
)


class PhotoSearcher:
    """
    High-level photo search orchestrator.

    Provides a clean interface for searching photos from any registered provider.

    Usage:
        searcher = PhotoSearcher()

        # Check available providers
        print(searcher.get_status())

        # Search a specific provider
        results = searcher.search("cats playing", "unsplash", count=5)
        for photo in results.photos:
            print(f"{photo.id}: {photo.width}x{photo.height}")
    """

    def __init__(self):
        self.registry = ProviderRegistry.get_instance()

    def search(
        self,
        query: str,
        provider_name: str,
        count: int = 10,
        page: int = 1
    ) -> SearchResult:
        """
        Search a specific provider for photos.

        Args:
            query: Search terms (e.g., "cat running in field")
            provider_name: Provider to search (e.g., "unsplash", "pexels", "pixabay")
            count: Number of results to return
            page: Page number for pagination

        Returns:
            SearchResult with matching photos

        Raises:
            KeyError: If provider_name is not found
            AuthenticationError: If API key is missing or invalid
            RateLimitError: If provider rate limit is exceeded
            SearchError: If search fails for other reasons
        """
        provider = self.registry.get(provider_name)

        if not provider.is_available:
            raise AuthenticationError(provider.get_missing_config_message())

        return provider.search(query, count, page)

    def get_status(self) -> Dict[str, Any]:
        """
        Get status of all registered providers.

        Returns:
            Dict with:
                - available_providers: List of configured provider names
                - unavailable_providers: Dict of unconfigured providers with help messages
                - total_registered: Total number of providers
        """
        return self.registry.get_status()

    def list_available(self) -> list:
        """List names of all properly configured providers."""
        return self.registry.list_available()

    def list_all(self) -> list:
        """List names of all registered providers (including unconfigured)."""
        return self.registry.list_all()


def format_results_text(result: SearchResult) -> str:
    """Format search results for human-readable output."""
    lines = [
        f"Search Results from {result.provider_name}",
        f"Query: '{result.query}'",
        f"Found: {len(result.photos)} of {result.total_available} total",
        "-" * 50
    ]

    for i, photo in enumerate(result.photos, 1):
        lines.append(f"\n{i}. ID: {photo.id}")
        lines.append(f"   Size: {photo.width}x{photo.height}")
        url_display = photo.download_url[:70] + "..." if len(photo.download_url) > 70 else photo.download_url
        lines.append(f"   URL: {url_display}")
        if photo.attribution.photographer_name:
            lines.append(f"   Photographer: {photo.attribution.photographer_name}")

    if result.has_more:
        lines.append(f"\nMore results available (page {result.page + 1})")

    return "\n".join(lines)


def format_results_json(result: SearchResult) -> str:
    """Format search results as JSON."""
    import json
    from dataclasses import asdict

    def serialize(obj):
        """Custom serializer for dataclasses and enums."""
        if hasattr(obj, "__dataclass_fields__"):
            d = asdict(obj)
            # Handle enum values
            for key, value in d.items():
                if hasattr(value, "value"):
                    d[key] = value.value
                elif isinstance(value, dict):
                    for k, v in value.items():
                        if hasattr(v, "value"):
                            value[k] = v.value
            return d
        elif hasattr(obj, "value"):
            return obj.value
        return str(obj)

    data = {
        "provider": result.provider_name,
        "query": result.query,
        "total_available": result.total_available,
        "page": result.page,
        "has_more": result.has_more,
        "count": len(result.photos),
        "photos": [serialize(p) for p in result.photos]
    }

    return json.dumps(data, indent=2, default=str)


def print_status():
    """Print provider status to console."""
    searcher = PhotoSearcher()
    status = searcher.get_status()

    print("Photo Provider Status")
    print("=" * 40)

    if status["available_providers"]:
        print(f"\nAvailable ({len(status['available_providers'])}):")
        for name in status["available_providers"]:
            print(f"  - {name}")
    else:
        print("\nNo providers configured!")

    if status["unavailable_providers"]:
        print(f"\nNot Configured ({len(status['unavailable_providers'])}):")
        for name, msg in status["unavailable_providers"].items():
            print(f"  - {name}")
            print(f"    {msg}")

    print(f"\nTotal registered: {status['total_registered']}")


# CLI support when run directly
if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Search for photos")
    parser.add_argument("query", nargs="?", help="Search query")
    parser.add_argument("-s", "--site", default="unsplash", help="Provider (default: unsplash)")
    parser.add_argument("-n", "--number", type=int, default=10, help="Number of results")
    parser.add_argument("--json", action="store_true", help="Output as JSON")
    parser.add_argument("--status", action="store_true", help="Show provider status")

    args = parser.parse_args()

    if args.status:
        print_status()
        sys.exit(0)

    if not args.query:
        parser.print_help()
        sys.exit(1)

    try:
        searcher = PhotoSearcher()
        result = searcher.search(args.query, args.site, args.number)

        if args.json:
            print(format_results_json(result))
        else:
            print(format_results_text(result))

    except KeyError as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)
    except AuthenticationError as e:
        print(f"Authentication Error: {e}", file=sys.stderr)
        sys.exit(1)
    except RateLimitError as e:
        print(f"Rate Limit Error: {e}", file=sys.stderr)
        sys.exit(1)
    except SearchError as e:
        print(f"Search Error: {e}", file=sys.stderr)
        sys.exit(1)
