"""
Google Custom Search photo provider implementation.

API Documentation: https://developers.google.com/custom-search/v1/overview

Environment Variables Required:
    GOOGLE_API_KEY: Your Google API key
    GOOGLE_CX: Your Custom Search Engine ID

Rate Limits:
    - 100 queries/day (free tier)
    - $5 per 1000 queries after

IMPORTANT: Google Images search returns images from the web.
License status is UNKNOWN - verify before commercial use!
"""

from typing import Dict, Any
import requests

from .base import (
    BasePhotoProvider,
    ProviderConfig,
    PhotoResult,
    SearchResult,
    Attribution,
    RateLimitConfig,
    LicenseType,
    AuthenticationError,
    RateLimitError,
    SearchError,
)


class GoogleProvider(BasePhotoProvider):
    """
    Provider for Google Custom Search image search.

    WARNING: Images from Google search have UNKNOWN licensing.
    Always verify usage rights before commercial use.

    Requires setting up a Programmable Search Engine:
    https://programmablesearchengine.google.com/
    """

    name = "google"
    display_name = "Google Images"
    env_keys = ["GOOGLE_API_KEY", "GOOGLE_CX"]
    base_url = "https://www.googleapis.com/customsearch/v1"
    rate_limit = RateLimitConfig(
        requests_per_hour=10,  # ~100/day spread across hours
        requests_per_day=100,  # Free tier
        retry_after_seconds=86400  # Daily reset
    )
    license_type = LicenseType.UNKNOWN

    @property
    def is_available(self) -> bool:
        """Check if both required keys are configured."""
        return (
            self.config.api_key is not None
            and self.config.additional_keys.get("GOOGLE_CX")
        )

    def get_missing_config_message(self) -> str:
        """Return a helpful message about missing configuration."""
        import os
        missing = []
        if not os.environ.get("GOOGLE_API_KEY"):
            missing.append("GOOGLE_API_KEY")
        if not os.environ.get("GOOGLE_CX"):
            missing.append("GOOGLE_CX")

        if not missing:
            return ""
        return f"Google Images requires: {', '.join(missing)}. " \
               "Create a Programmable Search Engine at " \
               "https://programmablesearchengine.google.com/"

    def _handle_response_errors(self, response: requests.Response) -> None:
        """Check response for errors and raise appropriate exceptions."""
        if response.status_code == 401:
            raise AuthenticationError(
                "Invalid Google API key. Check GOOGLE_API_KEY."
            )
        elif response.status_code == 403:
            error_data = response.json().get("error", {})
            if "quota" in str(error_data).lower():
                raise RateLimitError(
                    "Google Custom Search daily quota exceeded (100/day free).",
                    retry_after=86400
                )
            raise AuthenticationError(f"Access forbidden: {error_data.get('message', '')}")
        elif response.status_code == 400:
            error_data = response.json().get("error", {})
            raise SearchError(f"Invalid request: {error_data.get('message', '')}")
        elif response.status_code != 200:
            raise SearchError(
                f"Google API error: {response.status_code} - {response.text}"
            )

    def _parse_photo(self, data: Dict[str, Any]) -> PhotoResult:
        """Parse a single image from the API response."""
        image_info = data.get("image", {})

        attribution = Attribution(
            photographer_name=None,  # Google doesn't provide this
            source_name="Google Images",
            source_url=data.get("image", {}).get("contextLink", ""),
            license_type=LicenseType.UNKNOWN,
            requires_attribution=True
        )

        return PhotoResult(
            id=data.get("link", ""),  # Use image URL as ID
            preview_url=data.get("image", {}).get("thumbnailLink", ""),
            download_url=data.get("link", ""),
            width=image_info.get("width", 0),
            height=image_info.get("height", 0),
            attribution=attribution,
            raw_data=data
        )

    def search(self, query: str, count: int = 10, page: int = 1) -> SearchResult:
        """
        Search Google Images for photos matching the query.

        Args:
            query: Search terms
            count: Number of results (max 10 per request due to API limits)
            page: Page number for pagination

        Returns:
            SearchResult with matching photos

        Note:
            Google Custom Search API only returns max 10 results per request.
            Use pagination (page parameter) for more results.
        """
        if not self.is_available:
            raise AuthenticationError(self.get_missing_config_message())

        # Google allows max 10 per request
        num = min(count, 10)
        start = (page - 1) * 10 + 1  # Google uses 1-based start index

        try:
            response = requests.get(
                self.base_url,
                params={
                    "key": self.config.api_key,
                    "cx": self.config.additional_keys.get("GOOGLE_CX"),
                    "q": query,
                    "searchType": "image",
                    "num": num,
                    "start": start
                },
                timeout=30
            )
        except requests.RequestException as e:
            raise SearchError(f"Network error: {e}")

        self._handle_response_errors(response)

        data = response.json()
        items = data.get("items", [])
        photos = [self._parse_photo(item) for item in items]

        # Extract total results from search information
        search_info = data.get("searchInformation", {})
        total = int(search_info.get("totalResults", 0))

        return SearchResult(
            photos=photos,
            total_available=total,
            query=query,
            provider_name=self.display_name,
            page=page,
            has_more=len(items) == num and start + num <= total
        )

    def get_download_url(self, photo: PhotoResult) -> str:
        """Get download URL (direct link to image)."""
        return photo.download_url

    def get_attribution(self, photo: PhotoResult) -> Attribution:
        """Get attribution info (already embedded in PhotoResult)."""
        return photo.attribution


# For auto-discovery
PROVIDER_CLASS = GoogleProvider
