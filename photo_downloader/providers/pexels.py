"""
Pexels photo provider implementation.

API Documentation: https://www.pexels.com/api/documentation/

Environment Variables Required:
    PEXELS_API_KEY: Your Pexels API key

Rate Limits:
    - 200 requests/hour
    - 20,000 requests/month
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


class PexelsProvider(BasePhotoProvider):
    """
    Provider for Pexels photo search and download.

    Pexels provides free stock photos with a permissive license.
    Attribution is appreciated but not required.
    """

    name = "pexels"
    display_name = "Pexels"
    env_keys = ["PEXELS_API_KEY"]
    base_url = "https://api.pexels.com/v1"
    rate_limit = RateLimitConfig(
        requests_per_hour=200,
        requests_per_month=20000
    )
    license_type = LicenseType.PEXELS

    def _get_headers(self) -> Dict[str, str]:
        """Get authorization headers for API requests."""
        return {"Authorization": self.config.api_key}

    def _handle_response_errors(self, response: requests.Response) -> None:
        """Check response for errors and raise appropriate exceptions."""
        if response.status_code == 401:
            raise AuthenticationError(
                "Invalid Pexels API key. Check PEXELS_API_KEY."
            )
        elif response.status_code == 429:
            raise RateLimitError(
                "Pexels rate limit exceeded. Try again later.",
                retry_after=3600
            )
        elif response.status_code != 200:
            raise SearchError(
                f"Pexels API error: {response.status_code} - {response.text}"
            )

    def _parse_photo(self, data: Dict[str, Any]) -> PhotoResult:
        """Parse a single photo from the API response."""
        src = data.get("src", {})

        attribution = Attribution(
            photographer_name=data.get("photographer"),
            photographer_username=None,  # Pexels doesn't provide username
            source_name="Pexels",
            source_url=data.get("url", ""),
            license_type=LicenseType.PEXELS,
            requires_attribution=True  # Appreciated but not required
        )

        return PhotoResult(
            id=str(data.get("id", "")),
            preview_url=src.get("medium", src.get("small", "")),
            download_url=src.get("original", ""),
            width=data.get("width", 0),
            height=data.get("height", 0),
            attribution=attribution,
            raw_data=data
        )

    def search(self, query: str, count: int = 10, page: int = 1) -> SearchResult:
        """
        Search Pexels for photos matching the query.

        Args:
            query: Search terms
            count: Number of results (max 80 per page)
            page: Page number for pagination

        Returns:
            SearchResult with matching photos
        """
        if not self.is_available:
            raise AuthenticationError(self.get_missing_config_message())

        # Pexels allows up to 80 per page
        per_page = min(count, 80)

        try:
            response = requests.get(
                f"{self.base_url}/search",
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
        photos = [self._parse_photo(p) for p in data.get("photos", [])]
        total = data.get("total_results", 0)

        return SearchResult(
            photos=photos,
            total_available=total,
            query=query,
            provider_name=self.display_name,
            page=page,
            has_more="next_page" in data
        )

    def get_download_url(self, photo: PhotoResult) -> str:
        """Get download URL (Pexels doesn't require tracking)."""
        return photo.download_url

    def get_attribution(self, photo: PhotoResult) -> Attribution:
        """Get attribution info (already embedded in PhotoResult)."""
        return photo.attribution


# For auto-discovery
PROVIDER_CLASS = PexelsProvider
