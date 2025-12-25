"""
Pixabay photo provider implementation.

API Documentation: https://pixabay.com/api/docs/

Environment Variables Required:
    PIXABAY_API_KEY: Your Pixabay API key

Rate Limits:
    - 100 requests per minute
    - Results must be cached for 24 hours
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


class PixabayProvider(BasePhotoProvider):
    """
    Provider for Pixabay photo search and download.

    Pixabay provides royalty-free images, videos, and music under the
    Pixabay Content License. No attribution is required, but appreciated.
    Images can be used for commercial purposes.
    """

    name = "pixabay"
    display_name = "Pixabay"
    env_keys = ["PIXABAY_API_KEY"]
    base_url = "https://pixabay.com/api"
    rate_limit = RateLimitConfig(
        requests_per_hour=6000,  # 100 per minute = 6000 per hour
        retry_after_seconds=60
    )
    license_type = LicenseType.PIXABAY

    def _get_headers(self) -> Dict[str, str]:
        """Get headers for API requests (Pixabay uses query params for auth)."""
        return {
            "Accept": "application/json"
        }

    def _handle_response_errors(self, response: requests.Response) -> None:
        """Check response for errors and raise appropriate exceptions."""
        if response.status_code == 400:
            raise AuthenticationError(
                "Invalid Pixabay API key. Check PIXABAY_API_KEY."
            )
        elif response.status_code == 429:
            raise RateLimitError(
                "Pixabay rate limit exceeded. Wait a moment before retrying.",
                retry_after=60
            )
        elif response.status_code != 200:
            raise SearchError(
                f"Pixabay API error: {response.status_code} - {response.text}"
            )

    def _parse_photo(self, data: Dict[str, Any]) -> PhotoResult:
        """Parse a single photo from the API response."""
        attribution = Attribution(
            photographer_name=data.get("user"),
            photographer_username=str(data.get("user_id", "")),
            source_name="Pixabay",
            source_url=data.get("pageURL", ""),
            license_type=LicenseType.PIXABAY,
            requires_attribution=False  # Pixabay doesn't require attribution
        )

        return PhotoResult(
            id=str(data.get("id", "")),
            preview_url=data.get("previewURL", data.get("webformatURL", "")),
            download_url=data.get("largeImageURL", data.get("webformatURL", "")),
            width=data.get("imageWidth", data.get("webformatWidth", 0)),
            height=data.get("imageHeight", data.get("webformatHeight", 0)),
            attribution=attribution,
            raw_data=data
        )

    def search(self, query: str, count: int = 10, page: int = 1) -> SearchResult:
        """
        Search Pixabay for photos matching the query.

        Args:
            query: Search terms
            count: Number of results (max 200 per page)
            page: Page number for pagination

        Returns:
            SearchResult with matching photos
        """
        if not self.is_available:
            raise AuthenticationError(self.get_missing_config_message())

        # Pixabay allows 3-200 per page
        per_page = min(max(count, 3), 200)

        try:
            response = requests.get(
                self.base_url,
                headers=self._get_headers(),
                params={
                    "key": self.config.api_key,
                    "q": query,
                    "per_page": per_page,
                    "page": page,
                    "image_type": "photo",
                    "safesearch": "true"
                },
                timeout=30
            )
        except requests.RequestException as e:
            raise SearchError(f"Network error: {e}")

        self._handle_response_errors(response)

        data = response.json()
        photos = [self._parse_photo(p) for p in data.get("hits", [])]
        total = data.get("totalHits", 0)

        return SearchResult(
            photos=photos,
            total_available=total,
            query=query,
            provider_name=self.display_name,
            page=page,
            has_more=total > page * per_page
        )

    def get_download_url(self, photo: PhotoResult) -> str:
        """
        Get download URL for a photo.

        Pixabay doesn't require download tracking like Unsplash,
        so we just return the URL directly.
        """
        return photo.download_url

    def get_attribution(self, photo: PhotoResult) -> Attribution:
        """Get attribution info (already embedded in PhotoResult)."""
        return photo.attribution


# For auto-discovery
PROVIDER_CLASS = PixabayProvider
