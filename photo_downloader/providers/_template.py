"""
TEMPLATE: Copy this file to create a new photo provider.

Instructions:
1. Copy this file to a new name (e.g., flickr.py) - remove the underscore prefix
2. Update the class name and all marked [CHANGE] sections
3. Implement the abstract methods
4. The provider will be auto-discovered on next import

Example providers to reference:
- unsplash.py - Shows download tracking requirement
- pexels.py - Simple implementation
- google.py - Shows multiple API keys requirement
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


class TemplateProvider(BasePhotoProvider):  # [CHANGE] Rename class
    """
    [CHANGE] Add description of the provider.

    API Documentation: [CHANGE] Add link to API docs

    Environment Variables Required:
        [CHANGE] List required env vars

    Rate Limits:
        [CHANGE] Document rate limits
    """

    # [CHANGE] All of these class attributes
    name = "template"                           # Unique identifier (lowercase)
    display_name = "Template Provider"          # Human-readable name
    env_keys = ["TEMPLATE_API_KEY"]             # Required environment variables
    base_url = "https://api.example.com"        # API base URL
    rate_limit = RateLimitConfig(
        requests_per_hour=1000,
        requests_per_day=10000
    )
    license_type = LicenseType.UNKNOWN          # Or use existing: UNSPLASH, PEXELS, etc.

    def _get_headers(self) -> Dict[str, str]:
        """[CHANGE] Return headers required for API authentication."""
        return {
            "Authorization": f"Bearer {self.config.api_key}"
        }

    def _handle_response_errors(self, response: requests.Response) -> None:
        """[CHANGE] Handle API-specific error responses."""
        if response.status_code == 401:
            raise AuthenticationError(
                f"Invalid {self.display_name} API key. Check {self.env_keys[0]}."
            )
        elif response.status_code == 429:
            raise RateLimitError(
                f"{self.display_name} rate limit exceeded.",
                retry_after=3600
            )
        elif response.status_code != 200:
            raise SearchError(
                f"{self.display_name} API error: {response.status_code} - {response.text}"
            )

    def _parse_photo(self, data: Dict[str, Any]) -> PhotoResult:
        """[CHANGE] Parse a single photo from the API response format."""
        return PhotoResult(
            id=data.get("id", ""),
            preview_url=data.get("thumbnail_url", ""),
            download_url=data.get("full_url", ""),
            width=data.get("width", 0),
            height=data.get("height", 0),
            attribution=Attribution(
                photographer_name=data.get("author"),
                photographer_username=data.get("author_username"),
                source_name=self.display_name,
                source_url=data.get("page_url", ""),
                license_type=self.license_type,
                requires_attribution=True
            ),
            raw_data=data
        )

    def search(self, query: str, count: int = 10, page: int = 1) -> SearchResult:
        """
        [CHANGE] Implement search according to API documentation.

        Args:
            query: Search terms
            count: Number of results to return
            page: Page number for pagination

        Returns:
            SearchResult with matching photos
        """
        if not self.is_available:
            raise AuthenticationError(self.get_missing_config_message())

        # [CHANGE] Adjust endpoint and parameters for your API
        try:
            response = requests.get(
                f"{self.base_url}/search",
                headers=self._get_headers(),
                params={
                    "q": query,
                    "per_page": count,
                    "page": page
                },
                timeout=30
            )
        except requests.RequestException as e:
            raise SearchError(f"Network error: {e}")

        self._handle_response_errors(response)

        # [CHANGE] Parse response according to API format
        data = response.json()
        photos = [self._parse_photo(p) for p in data.get("results", [])]

        return SearchResult(
            photos=photos,
            total_available=data.get("total", 0),
            query=query,
            provider_name=self.display_name,
            page=page,
            has_more=data.get("has_next", False)
        )

    def get_download_url(self, photo: PhotoResult) -> str:
        """
        [CHANGE] Return download URL, handle any tracking requirements.

        Some APIs (like Unsplash) require calling a tracking endpoint
        before downloading. If so, implement that here.
        """
        return photo.download_url

    def get_attribution(self, photo: PhotoResult) -> Attribution:
        """Get attribution (usually just return what's in PhotoResult)."""
        return photo.attribution


# Required for auto-discovery - [CHANGE] Update class name
PROVIDER_CLASS = TemplateProvider
