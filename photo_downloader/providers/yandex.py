"""
Yandex Images search provider implementation.

Uses direct HTTP requests with BeautifulSoup for HTML parsing.
No API key required - works immediately!

Rate Limits:
    - No official limits, but aggressive requests will be blocked
    - Recommended: 2-3 second delay between searches
    - Uses User-Agent rotation to reduce blocking

IMPORTANT: Yandex returns images from across the web.
License status is UNKNOWN - verify before commercial use!
"""

import time
import random
import re
import json
from typing import Dict, Any, List, Optional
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


class YandexProvider(BasePhotoProvider):
    """
    Provider for Yandex Images search.

    WARNING: Images from Yandex have UNKNOWN licensing.
    Always verify usage rights before commercial use.

    No API key required - this provider works out of the box!
    Uses HTTP requests with BeautifulSoup for lightweight operation.
    """

    name = "yandex"
    display_name = "Yandex Images"
    env_keys = []  # No API key required!
    base_url = "https://yandex.com/images/search"
    rate_limit = RateLimitConfig(
        requests_per_hour=30,  # Conservative - Yandex is stricter
        retry_after_seconds=60
    )
    license_type = LicenseType.UNKNOWN

    # Pool of User-Agent strings for rotation
    USER_AGENTS = [
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:121.0) Gecko/20100101 Firefox/121.0",
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.2 Safari/605.1.15",
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    ]

    def __init__(self, config=None):
        """Initialize the provider."""
        super().__init__(config)
        self._session = requests.Session()
        self._last_search_time = 0
        self._min_delay = 2.5  # Minimum seconds between requests

    def _get_headers(self) -> Dict[str, str]:
        """Get randomized headers for requests."""
        return {
            "User-Agent": random.choice(self.USER_AGENTS),
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9",
            "Accept-Encoding": "gzip, deflate, br",
            "Connection": "keep-alive",
            "Upgrade-Insecure-Requests": "1",
            "DNT": "1",
        }

    @property
    def is_available(self) -> bool:
        """Yandex is always available (no API key needed)."""
        return True

    def get_missing_config_message(self) -> str:
        """No configuration needed for Yandex."""
        return ""

    def _respect_rate_limit(self):
        """Ensure minimum delay between requests."""
        elapsed = time.time() - self._last_search_time
        if elapsed < self._min_delay:
            time.sleep(self._min_delay - elapsed)
        self._last_search_time = time.time()

    def _extract_images_from_html(self, html: str) -> List[Dict[str, Any]]:
        """
        Extract image data from Yandex HTML response.

        Yandex embeds image data in JSON within the HTML.
        """
        images = []

        try:
            from bs4 import BeautifulSoup
        except ImportError:
            raise SearchError(
                "beautifulsoup4 library not installed. "
                "Run: pip install beautifulsoup4"
            )

        soup = BeautifulSoup(html, "html.parser")

        # Method 1: Look for data-bem attributes containing image info
        for item in soup.find_all("div", {"class": re.compile(r"serp-item")}):
            try:
                data_bem = item.get("data-bem")
                if data_bem:
                    bem_data = json.loads(data_bem)
                    if "serp-item" in bem_data:
                        img_data = bem_data["serp-item"]
                        if "preview" in img_data:
                            preview = img_data["preview"]
                            images.append({
                                "url": preview.get("url", ""),
                                "width": preview.get("w", 0),
                                "height": preview.get("h", 0),
                                "source_url": img_data.get("url", ""),
                                "title": img_data.get("title", ""),
                                "snippet": img_data.get("snippet", ""),
                            })
            except (json.JSONDecodeError, KeyError, TypeError):
                continue

        # Method 2: Look for image tags with data-src
        if not images:
            for img in soup.find_all("img", {"class": re.compile(r"thumb")}):
                src = img.get("src") or img.get("data-src")
                if src and src.startswith("http"):
                    # Try to get dimensions
                    width = img.get("width", 0)
                    height = img.get("height", 0)
                    try:
                        width = int(width) if width else 0
                        height = int(height) if height else 0
                    except (ValueError, TypeError):
                        width, height = 0, 0

                    images.append({
                        "url": src,
                        "width": width,
                        "height": height,
                        "source_url": "",
                        "title": img.get("alt", ""),
                        "snippet": "",
                    })

        # Method 3: Look for JSON in script tags
        if not images:
            for script in soup.find_all("script"):
                if script.string and "serpList" in script.string:
                    try:
                        # Find JSON-like structures
                        matches = re.findall(
                            r'"origUrl"\s*:\s*"([^"]+)".*?"width"\s*:\s*(\d+).*?"height"\s*:\s*(\d+)',
                            script.string,
                            re.DOTALL
                        )
                        for url, w, h in matches:
                            images.append({
                                "url": url.replace("\\/", "/"),
                                "width": int(w),
                                "height": int(h),
                                "source_url": "",
                                "title": "",
                                "snippet": "",
                            })
                    except Exception:
                        continue

        return images

    def _parse_photo(self, data: Dict[str, Any], index: int) -> PhotoResult:
        """Parse a single image from the extracted data."""
        # Extract source domain
        source_url = data.get("source_url", "") or data.get("url", "")
        source_domain = ""
        if source_url:
            try:
                from urllib.parse import urlparse
                parsed = urlparse(source_url)
                source_domain = parsed.netloc
            except Exception:
                source_domain = "Unknown"

        attribution = Attribution(
            photographer_name=None,
            photographer_username=None,
            source_name=f"Yandex ({source_domain})" if source_domain else "Yandex Images",
            source_url=source_url,
            license_type=LicenseType.UNKNOWN,
            requires_attribution=True
        )

        return PhotoResult(
            id=f"yandex_{index}_{hash(data.get('url', '')) % 10000}",
            preview_url=data.get("url", ""),  # Yandex thumbnails are the same URL
            download_url=data.get("url", ""),
            width=data.get("width", 0) or 0,
            height=data.get("height", 0) or 0,
            attribution=attribution,
            raw_data=data
        )

    def search(self, query: str, count: int = 10, page: int = 1) -> SearchResult:
        """
        Search Yandex for images matching the query.

        Args:
            query: Search terms
            count: Number of results to return
            page: Page number for pagination (0-indexed internally)

        Returns:
            SearchResult with matching photos
        """
        self._respect_rate_limit()

        # Yandex uses 'p' parameter for pagination (0-indexed)
        params = {
            "text": query,
            "p": page - 1,  # Convert to 0-indexed
            "nomisspell": 1,  # Don't autocorrect
        }

        try:
            response = self._session.get(
                self.base_url,
                headers=self._get_headers(),
                params=params,
                timeout=30
            )

            # Check for blocking
            if response.status_code == 429:
                raise RateLimitError(
                    "Yandex rate limit exceeded. Wait before trying again.",
                    retry_after=60
                )
            elif response.status_code == 403:
                raise RateLimitError(
                    "Yandex temporarily blocked requests. Wait a few minutes.",
                    retry_after=180
                )
            elif response.status_code != 200:
                raise SearchError(
                    f"Yandex returned status {response.status_code}"
                )

            # Check for CAPTCHA
            if "captcha" in response.text.lower() or "robot" in response.text.lower():
                raise RateLimitError(
                    "Yandex CAPTCHA detected. Wait before trying again.",
                    retry_after=300
                )

        except requests.RequestException as e:
            raise SearchError(f"Network error: {e}")

        # Extract images from HTML
        raw_images = self._extract_images_from_html(response.text)

        # Limit to requested count
        raw_images = raw_images[:count]

        photos = [
            self._parse_photo(data, idx)
            for idx, data in enumerate(raw_images)
        ]

        return SearchResult(
            photos=photos,
            total_available=len(photos),  # Yandex doesn't give total count
            query=query,
            provider_name=self.display_name,
            page=page,
            has_more=len(raw_images) >= count
        )

    def get_download_url(self, photo: PhotoResult) -> str:
        """Get download URL (direct link to image)."""
        return photo.download_url

    def get_attribution(self, photo: PhotoResult) -> Attribution:
        """Get attribution info (already embedded in PhotoResult)."""
        return photo.attribution


# For auto-discovery
PROVIDER_CLASS = YandexProvider
