"""
DuckDuckGo image search provider implementation.

Uses the duckduckgo_search library for image retrieval.
No API key required - works immediately!

Library Documentation: https://pypi.org/project/duckduckgo-search/

Rate Limits:
    - No official limits, but aggressive requests will be rate-limited
    - Recommended: 1-2 second delay between searches

IMPORTANT: DuckDuckGo returns images from across the web.
License status is UNKNOWN - verify before commercial use!
"""

import time
from typing import Dict, Any, List

from .base import (
    BasePhotoProvider,
    PhotoResult,
    SearchResult,
    Attribution,
    RateLimitConfig,
    LicenseType,
    AuthenticationError,
    RateLimitError,
    SearchError,
)


class DuckDuckGoProvider(BasePhotoProvider):
    """
    Provider for DuckDuckGo image search.

    WARNING: Images from DuckDuckGo have UNKNOWN licensing.
    Always verify usage rights before commercial use.

    No API key required - this provider works out of the box!
    """

    name = "duckduckgo"
    display_name = "DuckDuckGo"
    env_keys = []  # No API key required!
    base_url = "https://duckduckgo.com"
    rate_limit = RateLimitConfig(
        requests_per_hour=60,  # Conservative estimate
        retry_after_seconds=30
    )
    license_type = LicenseType.UNKNOWN

    def __init__(self, config=None):
        """Initialize the provider."""
        super().__init__(config)
        self._ddgs = None
        self._last_search_time = 0
        self._min_delay = 1.5  # Minimum seconds between requests

    def _get_ddgs(self):
        """Lazy-load the DDGS client."""
        if self._ddgs is None:
            try:
                from duckduckgo_search import DDGS
                self._ddgs = DDGS()
            except ImportError:
                raise SearchError(
                    "duckduckgo_search library not installed. "
                    "Run: pip install duckduckgo_search"
                )
        return self._ddgs

    @property
    def is_available(self) -> bool:
        """DuckDuckGo is always available (no API key needed)."""
        return True

    def get_missing_config_message(self) -> str:
        """No configuration needed for DuckDuckGo."""
        return ""

    def _respect_rate_limit(self):
        """Ensure minimum delay between requests."""
        elapsed = time.time() - self._last_search_time
        if elapsed < self._min_delay:
            time.sleep(self._min_delay - elapsed)
        self._last_search_time = time.time()

    def _parse_photo(self, data: Dict[str, Any], index: int) -> PhotoResult:
        """Parse a single image from the DDG response."""
        # Extract source domain from URL
        source_url = data.get("url", "")
        source_domain = ""
        if source_url:
            try:
                from urllib.parse import urlparse
                parsed = urlparse(source_url)
                source_domain = parsed.netloc
            except Exception:
                source_domain = "Unknown"

        attribution = Attribution(
            photographer_name=None,  # DDG doesn't provide photographer info
            photographer_username=None,
            source_name=f"DuckDuckGo ({source_domain})",
            source_url=source_url,
            license_type=LicenseType.UNKNOWN,
            requires_attribution=True
        )

        return PhotoResult(
            id=f"ddg_{index}_{hash(data.get('image', '')) % 10000}",
            preview_url=data.get("thumbnail", ""),
            download_url=data.get("image", ""),
            width=data.get("width", 0) or 0,
            height=data.get("height", 0) or 0,
            attribution=attribution,
            raw_data=data
        )

    def search(self, query: str, count: int = 10, page: int = 1) -> SearchResult:
        """
        Search DuckDuckGo for images matching the query.

        Args:
            query: Search terms
            count: Number of results to return (max ~100 reliable)
            page: Page number (note: DDG doesn't support true pagination,
                  so we fetch more results and slice)

        Returns:
            SearchResult with matching photos
        """
        self._respect_rate_limit()

        # Calculate how many results we need based on page
        results_needed = page * count

        try:
            ddgs = self._get_ddgs()

            # DDG returns results as a generator, we convert to list
            raw_results = list(ddgs.images(
                keywords=query,
                max_results=min(results_needed, 100),  # Cap at 100 for reliability
                safesearch="moderate"
            ))

        except Exception as e:
            error_msg = str(e).lower()
            if "ratelimit" in error_msg:
                raise RateLimitError(
                    "DuckDuckGo rate limit exceeded. Wait a moment and try again.",
                    retry_after=30
                )
            raise SearchError(f"DuckDuckGo search failed: {e}")

        # Handle pagination by slicing results
        start_idx = (page - 1) * count
        end_idx = start_idx + count
        page_results = raw_results[start_idx:end_idx]

        photos = [
            self._parse_photo(data, idx + start_idx)
            for idx, data in enumerate(page_results)
        ]

        return SearchResult(
            photos=photos,
            total_available=len(raw_results),
            query=query,
            provider_name=self.display_name,
            page=page,
            has_more=end_idx < len(raw_results)
        )

    def get_download_url(self, photo: PhotoResult) -> str:
        """Get download URL (direct link to image)."""
        return photo.download_url

    def get_attribution(self, photo: PhotoResult) -> Attribution:
        """Get attribution info (already embedded in PhotoResult)."""
        return photo.attribution


# For auto-discovery
PROVIDER_CLASS = DuckDuckGoProvider
