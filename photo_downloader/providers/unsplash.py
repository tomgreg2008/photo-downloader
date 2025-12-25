"""
Unsplash photo provider implementation.

API Documentation: https://unsplash.com/documentation

Environment Variables Required:
    UNSPLASH_ACCESS_KEY: Your Unsplash API access key

Rate Limits:
    - Demo: 50 requests/hour
    - Production: 5000 requests/hour
"""

from typing import Dict, Any
import requests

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


class UnsplashProvider(BasePhotoProvider):
    """
    Provider for Unsplash photo search and download.

    Unsplash provides high-quality, free photos with a permissive license.
    Attribution is required but photos can be used for commercial purposes.
    """

    name = "unsplash"
    display_name = "Unsplash"
    env_keys = ["UNSPLASH_ACCESS_KEY"]
    base_url = "https://api.unsplash.com"
    rate_limit = RateLimitConfig(
        requests_per_hour=50,  # Demo limit; production is 5000
        retry_after_seconds=60
    )
    license_type = LicenseType.UNSPLASH

    def _get_headers(self) -> Dict[str, str]:
        """Get authorization headers for API requests."""
        return {
            "Authorization": f"Client-ID {self.config.api_key}",
            "Accept-Version": "v1"
        }

    def _handle_response_errors(self, response: requests.Response) -> None:
        """Check response for errors and raise appropriate exceptions."""
        if response.status_code == 401:
            raise AuthenticationError(
                "Invalid Unsplash API key. Check UNSPLASH_ACCESS_KEY."
            )
        elif response.status_code == 403:
            remaining = response.headers.get("X-Ratelimit-Remaining", "0")
            if remaining == "0":
                raise RateLimitError(
                    "Unsplash rate limit exceeded. Limit resets hourly.",
                    retry_after=3600
                )
            raise AuthenticationError("Access forbidden. Check API key permissions.")
        elif response.status_code != 200:
            raise SearchError(
                f"Unsplash API error: {response.status_code} - {response.text}"
            )

    def _parse_photo(self, data: Dict[str, Any]) -> PhotoResult:
        """Parse a single photo from the API response."""
        user = data.get("user", {})
        urls = data.get("urls", {})

        attribution = Attribution(
            photographer_name=user.get("name"),
            photographer_username=user.get("username"),
            source_name="Unsplash",
            source_url=data.get("links", {}).get("html", ""),
            license_type=LicenseType.UNSPLASH,
            requires_attribution=True
        )

        return PhotoResult(
            id=data.get("id", ""),
            preview_url=urls.get("small", urls.get("thumb", "")),
            download_url=urls.get("raw", urls.get("full", "")),
            width=data.get("width", 0),
            height=data.get("height", 0),
            attribution=attribution,
            raw_data=data
        )

    def search(self, query: str, count: int = 10, page: int = 1) -> SearchResult:
        """
        Search Unsplash for photos matching the query.

        Args:
            query: Search terms
            count: Number of results (max 30 per page)
            page: Page number for pagination

        Returns:
            SearchResult with matching photos
        """
        if not self.is_available:
            raise AuthenticationError(self.get_missing_config_message())

        # Unsplash allows max 30 per page
        per_page = min(count, 30)

        try:
            response = requests.get(
                f"{self.base_url}/search/photos",
                headers=self._get_headers(),
                params={
                    "query": query,
                    "per_page": per_page,
                    "page": page
                },
                timeout=30
            )
        except requests.RequestException as e:
            raise SearchError(f"Network error: {e}")

        self._handle_response_errors(response)

        data = response.json()
        photos = [self._parse_photo(p) for p in data.get("results", [])]
        total = data.get("total", 0)

        # Extract rate limit info from headers
        rate_remaining = response.headers.get("X-Ratelimit-Remaining")

        return SearchResult(
            photos=photos,
            total_available=total,
            query=query,
            provider_name=self.display_name,
            page=page,
            has_more=total > page * per_page,
            rate_limit_remaining=int(rate_remaining) if rate_remaining else None
        )

    def get_download_url(self, photo: PhotoResult) -> str:
        """
        Get download URL and trigger Unsplash download tracking.

        Unsplash requires calling their download endpoint to track downloads
        for photographer attribution.
        """
        # Trigger the download endpoint for attribution tracking
        download_location = photo.raw_data.get("links", {}).get("download_location")

        if download_location and self.is_available:
            try:
                # This call registers the download with Unsplash
                requests.get(
                    download_location,
                    headers=self._get_headers(),
                    timeout=10
                )
            except requests.RequestException:
                # Non-fatal - continue with download even if tracking fails
                pass

        return photo.download_url

    def get_attribution(self, photo: PhotoResult) -> Attribution:
        """Get attribution info (already embedded in PhotoResult)."""
        return photo.attribution


# For auto-discovery
PROVIDER_CLASS = UnsplashProvider
