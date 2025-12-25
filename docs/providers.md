# Photo Downloader - Reference Documentation

## API Overview

### Supported Providers

| Provider | API Key | Rate Limit | License |
|----------|---------|------------|---------|
| Unsplash | `UNSPLASH_ACCESS_KEY` | 50/hr (demo), 5000/hr (prod) | Unsplash License |
| Pexels | `PEXELS_API_KEY` | 200/hr, 20k/month | Pexels License |
| Google | `GOOGLE_API_KEY` + `GOOGLE_CX` | 100/day free | UNKNOWN |

### Unsplash

**Getting an API Key:**
1. Go to https://unsplash.com/developers
2. Create a new application
3. Copy the Access Key

**API Documentation:** https://unsplash.com/documentation

**Notes:**
- High quality photos, curated collection
- Attribution required but can use commercially
- Triggers download tracking for photographer stats

### Pexels

**Getting an API Key:**
1. Go to https://www.pexels.com/api/
2. Sign up and request API access
3. Copy your API key

**API Documentation:** https://www.pexels.com/api/documentation/

**Notes:**
- Good variety of stock photos
- Attribution appreciated but not required
- Can use commercially

### Google Images

**Getting API Keys:**
1. Go to https://console.cloud.google.com/
2. Create a project and enable Custom Search API
3. Create credentials (API key)
4. Go to https://programmablesearchengine.google.com/
5. Create a search engine with "Image search" enabled
6. Copy the Search Engine ID (cx)

**API Documentation:** https://developers.google.com/custom-search/v1/overview

**Notes:**
- Returns images from across the web
- License status is UNKNOWN - always verify
- Limited free tier (100/day)
- $5 per 1000 queries after free tier

---

## Provider Architecture

### Adding a New Provider

1. **Create provider file**: Copy `scripts/providers/_template.py` to `scripts/providers/newsite.py`

2. **Set class attributes**:
```python
class NewSiteProvider(BasePhotoProvider):
    name = "newsite"                    # Unique identifier
    display_name = "New Site"           # Human-readable name
    env_keys = ["NEWSITE_API_KEY"]      # Required env vars
    base_url = "https://api.newsite.com"
    rate_limit = RateLimitConfig(requests_per_hour=1000)
    license_type = LicenseType.UNKNOWN
```

3. **Implement abstract methods**:
```python
def search(self, query: str, count: int = 10, page: int = 1) -> SearchResult:
    """Search for photos matching the query."""
    ...

def get_download_url(self, photo: PhotoResult) -> str:
    """Get the final download URL (handle any tracking)."""
    ...

def get_attribution(self, photo: PhotoResult) -> Attribution:
    """Get attribution information."""
    ...
```

4. **Export for auto-discovery**:
```python
PROVIDER_CLASS = NewSiteProvider
```

### Data Classes

#### PhotoResult
```python
@dataclass
class PhotoResult:
    id: str                      # Unique photo identifier
    preview_url: str             # Low-res preview URL
    download_url: str            # Full-res download URL
    width: int                   # Original width
    height: int                  # Original height
    attribution: Attribution     # Credit info
    raw_data: Dict[str, Any]     # Original API response
```

#### SearchResult
```python
@dataclass
class SearchResult:
    photos: List[PhotoResult]    # Found photos
    total_available: int         # Total matching photos
    query: str                   # Search query used
    provider_name: str           # Provider display name
    page: int                    # Current page
    has_more: bool               # More results available
    rate_limit_remaining: int    # API calls remaining
```

#### Attribution
```python
@dataclass
class Attribution:
    photographer_name: str       # Photographer's name
    photographer_username: str   # Username/handle
    source_name: str             # "Unsplash", "Pexels", etc.
    source_url: str              # Link to original
    license_type: LicenseType    # License enum
    requires_attribution: bool   # Must credit?
```

### Exception Types

| Exception | When Raised |
|-----------|-------------|
| `ProviderError` | Base exception for all provider errors |
| `AuthenticationError` | Invalid or missing API key |
| `RateLimitError` | Rate limit exceeded |
| `SearchError` | Search operation failed |

---

## CLI Reference

### Main Command

```bash
python main.py [OPTIONS]
```

### Options

| Option | Short | Description |
|--------|-------|-------------|
| `--site` | `-s` | Photo source (unsplash, pexels, google) |
| `--subject` | `-q` | Search query |
| `--size` | `-z` | Target size WIDTHxHEIGHT |
| `--number` | `-n` | Number of photos (default: 5) |
| `--fit` | `-f` | Resize mode: crop, fit, stretch |
| `--output` | `-o` | Output directory (default: ./images) |
| `--no-resize` | | Download without resizing |
| `--no-credits` | | Skip credits.txt generation |
| `--status` | | Show provider configuration |
| `--search-only` | | Search without downloading |
| `--quiet` | | Minimal output |

### Examples

```bash
# Basic usage
python main.py -s unsplash -q "coffee shop" -z 800x600 -n 5

# Pexels with custom output
python main.py -s pexels -q "nature" -z 1920x1080 -n 10 -o ./nature_photos

# Google with fit mode
python main.py -s google -q "abstract art" -z 1000x1000 -f fit -n 3

# Download only (no resize)
python main.py -s unsplash -q "cats" -n 5 --no-resize

# Check provider status
python main.py --status

# Search only (preview results)
python main.py -s pexels -q "dogs" -n 10 --search-only
```

---

## Output Format

### Directory Structure

```
./images/
├── unsplash_coffee_shop_001.jpg
├── unsplash_coffee_shop_002.jpg
├── unsplash_coffee_shop_003.jpg
└── credits.txt
```

### Filename Format

```
{provider}_{normalized_query}_{index:03d}.jpg
```

- Provider: lowercase provider name
- Query: lowercase, spaces→underscores, special chars removed, max 30 chars
- Index: 3-digit zero-padded number

### Credits File Format

```
# Photo Credits
# Generated by Photo Downloader
# Date: 2025-01-15 14:30

unsplash_coffee_shop_001.jpg
  Photographer: John Smith (@johnsmith)
  Source: Unsplash
  URL: https://unsplash.com/photos/abc123
  License: Unsplash License

unsplash_coffee_shop_002.jpg
  Photographer: Jane Doe (@janedoe)
  Source: Unsplash
  URL: https://unsplash.com/photos/def456
  License: Unsplash License
```

---

## Resize Modes

### Crop (Default)

Scales image to cover target dimensions, then center crops excess.

- **Use for**: Thumbnails, image grids, social media
- **Pros**: Exact dimensions, no letterboxing
- **Cons**: May crop important parts of image

### Fit

Scales image to fit within target bounds, adds white letterbox/pillarbox if needed.

- **Use for**: Preserving entire image, galleries
- **Pros**: No cropping, sees full image
- **Cons**: May have white bars

### Stretch

Forces image to exact dimensions, may distort.

- **Use for**: Rare cases where distortion is acceptable
- **Pros**: Exact dimensions
- **Cons**: Distorts image if aspect ratios differ

---

## Troubleshooting

### "Provider not configured"

Set the required environment variable:
```bash
export UNSPLASH_ACCESS_KEY=your_key_here
```

### "Rate limit exceeded"

- Unsplash: Wait 1 hour or upgrade to production
- Pexels: Wait 1 hour
- Google: Wait until next day or pay for more

### "No results found"

- Try broader search terms
- Try a different provider
- Check spelling

### "Download failed"

- Check internet connection
- Some images may be temporarily unavailable
- The plugin will skip failed downloads and continue

### "Invalid size format"

Use format: `WIDTHxHEIGHT`
- Correct: `800x600`, `1920x1080`
- Wrong: `800 x 600`, `800*600`, `800,600`
