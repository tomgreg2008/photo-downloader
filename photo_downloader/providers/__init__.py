"""
Photo Provider Registry with Auto-Discovery.

This module automatically discovers and registers all provider classes
in the providers/ directory. To add a new provider:

1. Create a new .py file in this directory (e.g., newprovider.py)
2. Define a class that inherits from BasePhotoProvider
3. Optionally set PROVIDER_CLASS = YourProviderClass at module level
4. The provider will be automatically available

Files starting with underscore (_) are ignored.
"""

import importlib
import inspect
import pkgutil
import sys
from pathlib import Path
from typing import Dict, List, Optional, Type

from .base import (
    BasePhotoProvider,
    ProviderConfig,
    SearchResult,
    PhotoResult,
    Attribution,
    LicenseType,
    RateLimitConfig,
    ProviderError,
    AuthenticationError,
    RateLimitError,
    SearchError,
)


class ProviderRegistry:
    """
    Registry for managing photo providers with auto-discovery.

    Usage:
        # Get the global registry
        registry = ProviderRegistry.get_instance()

        # List available providers
        for name in registry.list_available():
            print(f"Provider: {name}")

        # Get a specific provider
        unsplash = registry.get("unsplash")
        results = unsplash.search("cats", count=5)
    """

    _instance: Optional["ProviderRegistry"] = None

    def __init__(self):
        self._providers: Dict[str, Type[BasePhotoProvider]] = {}
        self._instances: Dict[str, BasePhotoProvider] = {}
        self._discovered = False

    @classmethod
    def get_instance(cls) -> "ProviderRegistry":
        """Get the singleton registry instance."""
        if cls._instance is None:
            cls._instance = cls()
            cls._instance.discover_providers()
        return cls._instance

    @classmethod
    def reset(cls) -> None:
        """Reset the singleton instance (useful for testing)."""
        cls._instance = None

    def register(self, provider_class: Type[BasePhotoProvider]) -> None:
        """
        Manually register a provider class.

        Args:
            provider_class: A class that inherits from BasePhotoProvider
        """
        if not provider_class.name:
            raise ValueError(f"Provider {provider_class.__name__} must have a 'name' attribute")

        self._providers[provider_class.name] = provider_class

    def discover_providers(self) -> None:
        """
        Auto-discover all provider modules in this package.

        Scans all .py files in the providers/ directory (except those
        starting with _) and registers any BasePhotoProvider subclasses found.
        """
        if self._discovered:
            return

        package_dir = Path(__file__).parent

        for module_info in pkgutil.iter_modules([str(package_dir)]):
            # Skip private modules (starting with _) and base
            if module_info.name.startswith("_") or module_info.name == "base":
                continue

            try:
                module = importlib.import_module(f".{module_info.name}", package=__package__)

                # Check for explicit PROVIDER_CLASS
                if hasattr(module, "PROVIDER_CLASS"):
                    provider_class = module.PROVIDER_CLASS
                    if issubclass(provider_class, BasePhotoProvider):
                        self.register(provider_class)
                        continue

                # Otherwise, find all BasePhotoProvider subclasses in the module
                for name, obj in inspect.getmembers(module, inspect.isclass):
                    if (issubclass(obj, BasePhotoProvider)
                        and obj is not BasePhotoProvider
                        and obj.name):  # Must have a name defined
                        self.register(obj)

            except Exception as e:
                # Log but don't fail - allows graceful degradation
                print(f"Warning: Failed to load provider module '{module_info.name}': {e}",
                      file=sys.stderr)

        self._discovered = True

    def get(self, name: str, config: Optional[ProviderConfig] = None) -> BasePhotoProvider:
        """
        Get a provider instance by name.

        Args:
            name: Provider name (e.g., "unsplash", "pexels")
            config: Optional configuration (uses env vars if not provided)

        Returns:
            Initialized provider instance

        Raises:
            KeyError: If provider name is not found
        """
        if name not in self._providers:
            available = ", ".join(self._providers.keys())
            raise KeyError(f"Unknown provider '{name}'. Available: {available}")

        # Cache instances for reuse (without custom config)
        if config is None and name in self._instances:
            return self._instances[name]

        instance = self._providers[name](config)

        if config is None:
            self._instances[name] = instance

        return instance

    def list_all(self) -> List[str]:
        """List all registered provider names."""
        return list(self._providers.keys())

    def list_available(self) -> List[str]:
        """List only providers that are properly configured."""
        return [
            name for name in self._providers
            if self.get(name).is_available
        ]

    def list_unavailable(self) -> Dict[str, str]:
        """List unconfigured providers with their missing config messages."""
        result = {}
        for name in self._providers:
            provider = self.get(name)
            if not provider.is_available:
                result[name] = provider.get_missing_config_message()
        return result

    def get_status(self) -> Dict[str, any]:
        """Get status of all registered providers."""
        available = self.list_available()
        unavailable = self.list_unavailable()

        return {
            "available_providers": available,
            "unavailable_providers": unavailable,
            "total_registered": len(available) + len(unavailable)
        }


# Convenience functions for quick access
def get_provider(name: str) -> BasePhotoProvider:
    """Get a provider by name from the global registry."""
    return ProviderRegistry.get_instance().get(name)


def list_providers() -> List[str]:
    """List all available provider names."""
    return ProviderRegistry.get_instance().list_available()


def list_all_providers() -> List[str]:
    """List all registered provider names (including unconfigured)."""
    return ProviderRegistry.get_instance().list_all()


# Auto-discover on import
registry = ProviderRegistry.get_instance()

# Export commonly used items
__all__ = [
    # Base classes and types
    "BasePhotoProvider",
    "ProviderConfig",
    "SearchResult",
    "PhotoResult",
    "Attribution",
    "LicenseType",
    "RateLimitConfig",
    # Exceptions
    "ProviderError",
    "AuthenticationError",
    "RateLimitError",
    "SearchError",
    # Registry
    "ProviderRegistry",
    "registry",
    # Convenience functions
    "get_provider",
    "list_providers",
    "list_all_providers",
]
