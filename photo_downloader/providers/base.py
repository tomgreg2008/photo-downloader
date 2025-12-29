"""
Base provider interface and common data structures for photo providers.

To add a new provider:
1. Create a new file in providers/ (e.g., newprovider.py)
2. Subclass BasePhotoProvider
3. Implement: search(), get_download_url(), get_attribution()
4. Set class attributes: name, display_name, env_keys
5. The provider will be auto-discovered on import
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum
from typing import Optional, List, Dict, Any
import os


class LicenseType(Enum):
    """Known license types for attribution tracking."""
    UNSPLASH = "Unsplash License"
    PEXELS = "Pexels License"
    PIXABAY = "Pixabay Content License"
    CREATIVE_COMMONS = "Creative Commons"
    PUBLIC_DOMAIN = "Public Domain"
    UNKNOWN = "UNKNOWN - Verify before commercial use"


@dataclass
class RateLimitConfig:
    """Rate limiting configuration for a provider."""
    requests_per_hour: int
    requests_per_day: Optional[int] = None
    requests_per_month: Optional[int] = None
    retry_after_seconds: int = 60


@dataclass
class Attribution:
    """Attribution information for a photo."""
    photographer_name: Optional[str] = None
    photographer_username: Optional[str] = None
    source_name: str = ""
    source_url: str = ""
    license_type: LicenseType = LicenseType.UNKNOWN
    requires_attribution: bool = True

    def format_credits(self) -> str:
        """Format attribution for credits.txt file."""
        lines = []
        if self.photographer_name:
            username = f" (@{self.photographer_username})" if self.photographer_username else ""
            lines.append(f"  Photographer: {self.photographer_name}{username}")
        lines.append(f"  Source: {self.source_name}")
        lines.append(f"  URL: {self.source_url}")
        lines.append(f"  License: {self.license_type.value}")
        return "\n".join(lines)


@dataclass
class PhotoResult:
    """A single photo result from a search."""
    id: str
    preview_url: str              # Low-res preview for display
    download_url: str             # Full resolution download URL
    width: int
    height: int
    attribution: Attribution
    raw_data: Dict[str, Any] = field(default_factory=dict)

    @property
    def aspect_ratio(self) -> float:
        return self.width / self.height if self.height > 0 else 1.0


@dataclass
class SearchResult:
    """Results from a provider search operation."""
    photos: List[PhotoResult]
    total_available: int
    query: str
    provider_name: str
    page: int = 1
    has_more: bool = False
    rate_limit_remaining: Optional[int] = None


@dataclass
class ProviderConfig:
    """Configuration for a provider, typically from environment variables."""
    api_key: Optional[str] = None
    additional_keys: Dict[str, str] = field(default_factory=dict)

    @property
    def is_configured(self) -> bool:
        """Check if the provider has the required configuration."""
        return self.api_key is not None


class ProviderError(Exception):
    """Base exception for provider errors."""
    pass


class AuthenticationError(ProviderError):
    """Raised when API authentication fails."""
    pass


class RateLimitError(ProviderError):
    """Raised when rate limit is exceeded."""
    def __init__(self, message: str, retry_after: Optional[int] = None):
        super().__init__(message)
        self.retry_after = retry_after


class SearchError(ProviderError):
    """Raised when a search operation fails."""
    pass


class BasePhotoProvider(ABC):
    """
    Abstract base class for all photo providers.

    To create a new provider:
    1. Create a new file in the providers/ directory (e.g., newprovider.py)
    2. Subclass BasePhotoProvider
    3. Implement all abstract methods
    4. Set the class attributes (name, display_name, etc.)
    5. The provider will be auto-discovered on import

    Example:
        class PexelsProvider(BasePhotoProvider):
            name = "pexels"
            display_name = "Pexels"
            env_keys = ["PEXELS_API_KEY"]
            rate_limit = RateLimitConfig(requests_per_hour=200)

            def search(self, query: str, count: int = 10) -> SearchResult:
                # Implementation here
                ...
    """

    # Class attributes - must be overridden by subclasses
    name: str = ""                    # Unique identifier (e.g., "unsplash")
    display_name: str = ""            # Human-readable name (e.g., "Unsplash")
    env_keys: List[str] = []          # Required environment variable names
    rate_limit: RateLimitConfig = RateLimitConfig(requests_per_hour=100)
    base_url: str = ""                # API base URL
    license_type: LicenseType = LicenseType.UNKNOWN

    def __init__(self, config: Optional[ProviderConfig] = None):
        """
        Initialize the provider with optional configuration.

        Args:
            config: Provider configuration. If None, will attempt to load from environment.
        """
        self.config = config or self._load_config_from_env()
        self._last_request_time: float = 0
        self._request_count: int = 0

    def _load_config_from_env(self) -> ProviderConfig:
        """Load configuration from environment variables."""
        api_key = os.environ.get(self.env_keys[0]) if self.env_keys else None
        additional = {
            key: os.environ.get(key, "")
            for key in self.env_keys[1:]
        }
        return ProviderConfig(api_key=api_key, additional_keys=additional)

    @property
    def is_available(self) -> bool:
        """Check if this provider is properly configured and available."""
        return self.config.is_configured

    def get_missing_config_message(self) -> str:
        """Return a helpful message about missing configuration."""
        missing = [key for key in self.env_keys if not os.environ.get(key)]
        if not missing:
            return ""
        return f"{self.display_name} requires: {', '.join(missing)}. " \
               f"Run: export {missing[0]}=your_key"

    @abstractmethod
    def search(self, query: str, count: int = 10, page: int = 1) -> SearchResult:
        """
        Search for photos matching the query.

        Args:
            query: Search terms (e.g., "cat running in field")
            count: Number of results to return (max depends on provider)
            page: Page number for pagination

        Returns:
            SearchResult containing matching photos

        Raises:
            AuthenticationError: If API key is invalid
            RateLimitError: If rate limit is exceeded
            SearchError: If search fails for other reasons
        """
        pass

    @abstractmethod
    def get_download_url(self, photo: PhotoResult) -> str:
        """
        Get the final download URL for a photo.

        Some providers require triggering a download endpoint for attribution
        tracking (e.g., Unsplash). This method handles that.

        Args:
            photo: The photo to get the download URL for

        Returns:
            Direct URL to download the full-resolution image
        """
        pass

    @abstractmethod
    def get_attribution(self, photo: PhotoResult) -> Attribution:
        """
        Get attribution information for a photo.

        Args:
            photo: The photo to get attribution for

        Returns:
            Attribution object with photographer/license info
        """
        pass

    def validate_response(self, response: Any) -> bool:
        """
        Validate an API response (can be overridden for custom validation).

        Args:
            response: Raw API response

        Returns:
            True if response is valid
        """
        return response is not None

    def __repr__(self) -> str:
        status = "available" if self.is_available else "not configured"
        return f"<{self.__class__.__name__} ({self.name}): {status}>"
