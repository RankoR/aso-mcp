# ASO MCP Server

A Model Context Protocol (MCP) server for App Store Optimization (ASO) research in Google Play Store.

**Please note:** This MCP is a very early feature-limited prototype and is not yet ready for production use.

Built on top of [google-play-scraper](https://github.com/RankoR/google-play-scraper) - a Python library for scraping
Google Play Store data.

## Features

- **App Search** - Search for apps by keyword with price filtering
- **App Details** - Get comprehensive information about one app, up to 50 apps, or one app in many locales
- **App Reviews** - Fetch user reviews with sorting, filtering, and pagination
- **Collections & Categories** - Browse top free, top paid, grossing, new, and trending apps by category
- **Competitors** - Find similar apps and other apps of a developer
- **Keywords Research** - Get keyword suggestions, and the positions of apps in search results
- **Metadata Validation** - Validate titles, short descriptions, and full descriptions against Google Play limits
- **Country & Language Support** - Access all Google Play supported countries and languages
- **Proxy Rotation** - Optional proxy support with automatic rotation and retry on failure

## Installation

### Prerequisites

- Python 3.14+
- [uv](https://docs.astral.sh/uv/) (recommended) or pip

### Setup

```bash
# Clone the repository
git clone <repository-url>
cd aso-mcp-python

# Install dependencies with uv
uv sync

# Or with pip
pip install -e .

# Install development dependencies (for testing)
uv sync --extra dev
# Or with pip
pip install -e ".[dev]"
```

## Usage

### Running the Server

```bash
uv run python server.py
```

### Integration with AI Assistants

#### Claude Code

Add to `~/.claude/settings.json`:

```json
{
  "mcpServers": {
    "aso": {
      "command": "uv",
      "args": [
        "run",
        "python",
        "server.py"
      ],
      "cwd": "/path/to/aso-mcp-python"
    }
  }
}
```

#### Gemini CLI

Add to `~/.gemini/settings.json`:

```json
{
  "mcpServers": {
    "aso": {
      "command": "uv",
      "args": [
        "run",
        "python",
        "server.py"
      ],
      "cwd": "/path/to/aso-mcp-python"
    }
  }
}
```

## Available Tools

### App Search & Discovery

#### `google-play-search`

Search for apps in Google Play Store by keyword.

**Parameters:**

- `country` (string) - Country code (e.g., `us`, `de`, `jp`)
- `language` (string) - Language code (e.g., `en`, `de`, `ja`)
- `term` (string) - Search term
- `num` (integer, optional) - Number of results (default: 20)
- `price` (string, optional) - Price filter: "all", "free", or "paid" (default: "all")
- `full` (boolean, optional) - Add descriptions, icons, screenshots and videos (default: false)

**Returns:** List of app overviews with basic info (title, developer, score, installs, genre, price, etc.). The full form
is about 20 times larger. Google returns at most about 250 apps for a term.

#### `google-play-list`

Browse Google Play Store collections and categories.

**Parameters:**

- `country` (string) - Country code
- `language` (string) - Language code
- `collection` (string) - Collection type: `TOP_FREE`, `TOP_PAID`, `GROSSING`, `TOP_NEW_FREE`, `TOP_NEW_PAID`, or `TRENDING`
- `category` (string) - Category (e.g., "APPLICATION", "GAME_ACTION", "PRODUCTIVITY")
- `num` (integer, optional) - Number of results, at most 200 (default: 50)
- `age` (string, optional) - Age filter for the `FAMILY` categories: `FIVE_UNDER`, `SIX_EIGHT`, or `NINE_UP`
- `full` (boolean, optional) - Add descriptions, icons, screenshots and videos (default: false)

**Available Categories:**
- General: `APPLICATION`, `GAME`, `FAMILY`
- App Categories: `BUSINESS`, `EDUCATION`, `ENTERTAINMENT`, `FINANCE`, `HEALTH_AND_FITNESS`, `PRODUCTIVITY`, `TOOLS`, and more
- Game Categories: `GAME_ACTION`, `GAME_ADVENTURE`, `GAME_PUZZLE`, `GAME_RACING`, `GAME_STRATEGY`, and more

**Returns:** List of app overviews

#### `google-play-similar`

Get the apps that Google Play shows as similar to an app.

**Parameters:**

- `country` (string) - Country code
- `language` (string) - Language code
- `app_id` (string) - App package ID
- `num` (integer, optional) - Number of results (default: 20)
- `full` (boolean, optional) - Add descriptions, icons, screenshots and videos (default: false)

**Returns:** List of app overviews

#### `google-play-developer-apps`

Get the apps of a developer.

**Parameters:**

- `country` (string) - Country code
- `language` (string) - Language code
- `developer_id` (string) - Numeric ID, which is `developer_id` in the result of `google-play-app`
- `num` (integer, optional) - Number of results, at most about 150 (default: 20)
- `full` (boolean, optional) - Add descriptions, icons, screenshots and videos (default: false)

**Returns:** List of app overviews, which is empty for an unknown ID

#### `google-play-app`

Get comprehensive details about a specific app.

**Parameters:**

- `country` (string) - Country code
- `language` (string) - Language code
- `app_id` (string) - App package ID (e.g., "com.spotify.music")
- `include` (list of strings, optional) - Large parts to add (default: `DESCRIPTION`, `MEDIA`, `DEVELOPER`)

| Part          | Content                                                                         |
|---------------|---------------------------------------------------------------------------------|
| `DESCRIPTION` | Description, the original of a machine translation, release notes               |
| `MEDIA`       | Icon, screenshots, video, header image                                          |
| `DEVELOPER`   | Contacts, legal identity, privacy policy                                        |
| `DATA_SAFETY` | Data that the app collects and shares, as the developer declared it             |
| `PERMISSIONS` | Permissions in groups                                                           |
| `COUNTRIES`   | Codes of all countries where the app is offered                                 |

**Returns:** Detailed app information. Besides the requested parts it always has:
- Basic info (title, short description, developer, genre, tags)
- Ratings (score, ratings and reviews count, histogram) and the position in a chart
- Pricing (price, currency, sale, in-app purchases, ads)
- Install statistics (range and exact number)
- Technical details (version, Android version, target SDK, release/update dates)
- Content rating and availability

Fields without a value are left out.

#### `google-play-apps`

Get the details of up to 50 apps in one call, for example to compare competitors.

**Parameters:**

- `country` (string) - Country code
- `language` (string) - Language code
- `app_ids` (list of strings) - App package IDs
- `include` (list of strings, optional) - Large parts to add, as in `google-play-app` (default: none)

**Returns:** For each app its `app_id` with the details in `app`, or the reason of a failure in `error`

#### `google-play-app-locales`

Get the details of one app in up to 50 locales, for example to compare localized titles.

**Parameters:**

- `app_id` (string) - App package ID
- `locales` (list of objects) - Pairs such as `{"country": "de", "language": "de"}`
- `include` (list of strings, optional) - Large parts to add, as in `google-play-app` (default: none)

**Returns:** For each locale the details in `app`, or the reason of a failure in `error`. `score` depends on the country, and
`ratings` is worldwide. `chart_rank` can be from another chart in each country, so compare the name of the chart too.

#### `google-play-reviews`

Get user reviews for a specific app with pagination support.

**Parameters:**

- `country` (string) - Country code
- `language` (string) - Language code
- `app_id` (string) - App package ID
- `sort` (string, optional) - Sort order: `NEWEST`, `RATING`, or `HELPFULNESS` (default: `NEWEST`)
- `num` (integer, optional) - Number of reviews from 1 to 4500 (default: 100)
- `filter_rating` (integer, optional) - Filter by rating (1-5)
- `sentiment` (string, optional) - `POSITIVE` or `CRITICAL`, as detected by Google. Not together with `filter_rating`
- `device_type` (string, optional) - `PHONE`, `TABLET`, `WATCH`, `CHROMEBOOK`, `TV`, `CAR`, `PC`, or `XR`
- `app_version_code` (integer, optional) - `versionCode` of a build
- `keyword` (string, optional) - Word or phrase in the review. Only for the country `us`, and not with the sort `RATING` or
  `app_version_code`
- `continuation_token` (string, optional) - Token for fetching next page. Repeat the same sort and filters with it
- `full` (boolean, optional) - Add review IDs, user names and images, and answers to questions of Google (default: false)

**Returns:** Reviews with rating, text, app version, device type, developer reply (if any), and pagination token for next page

### Keywords Research

#### `google-play-suggest`

Get keyword suggestions for a given seed keyword.

**Parameters:**

- `country` (string) - Country code (e.g., `us`, `de`, `jp`)
- `language` (string) - Language code (e.g., `en`, `de`, `ja`)
- `keyword` (string) - Seed keyword or partial keyword

**Example:**

```
country: "us"
language: "en"
keyword: "calc"
```

**Returns:** List of suggested keywords like `["calculator", "calculator app", "calculator free", ...]`

#### `google-play-suggest-bulk`

Get keyword suggestions for up to 50 seed keywords in one call.

**Parameters:**

- `country` (string) - Country code
- `language` (string) - Language code
- `keywords` (list of strings) - Seed keywords or partial keywords

**Returns:** For each keyword its `suggestions`, or the reason of a failure in `error`

#### `google-play-keyword-rankings`

Get the positions of apps in the search results for several keywords, in one or more countries.

**Parameters:**

- `countries` (list of strings) - Country codes
- `language` (string) - Language code
- `app_ids` (list of strings) - Up to 20 app package IDs, for example of an app and its competitors
- `keywords` (list of strings) - Search terms. Keywords x countries can be at most 40
- `depth` (integer, optional) - Number of search results to check, at most 250 (default: 100)

**Returns:** For each country and keyword the number of checked results in `searched` and the positions in `ranks`, or the
reason of a failure in `error`:

```json
{"country": "us", "keyword": "habit tracker", "searched": 100, "ranks": {"com.example.app": 7, "com.example.other": null}}
```

A position is `null` when the app is not in the checked results.

### Metadata Validation

#### `google-play-validate-title`

Validate a title against Google Play's 30 character limit.

**Parameters:**

- `title` (string) - Title to validate

#### `google-play-validate-short-description`

Validate a short description against Google Play's 80 character limit.

**Parameters:**

- `short_description` (string) - Short description to validate

#### `google-play-validate-full-description`

Validate a full description against Google Play's 4000 character limit.

**Parameters:**

- `full_description` (string) - Full description to validate

**Returns:** Validation result with length, validity status, and any errors.

### Reference Data

#### `get-google-play-languages`

Get all language codes supported by Google Play.

#### `get-google-play-countries`

Get all country codes supported by Google Play.

#### `get-google-play-countries-with-languages`

Get the codes of the 120 main countries mapped to their languages. The other countries are only in
`get-google-play-countries`.

## Proxy Configuration

The server supports optional proxy rotation for requests to Google Play. This is useful for:

- Avoiding rate limiting
- Geographic distribution of requests
- IP rotation

### Setup

Set the `ASO_MCP_PROXIES` environment variable with a comma-separated list of proxy URLs:

```bash
export ASO_MCP_PROXIES="http://proxy1:8080,http://proxy2:8080,http://user:pass@proxy3:8080"
```

### With Claude Code

```json
{
  "mcpServers": {
    "aso": {
      "command": "uv",
      "args": [
        "run",
        "python",
        "server.py"
      ],
      "cwd": "/path/to/aso-mcp-python",
      "env": {
        "ASO_MCP_PROXIES": "http://proxy1:8080,http://proxy2:8080"
      }
    }
  }
}
```

### With Gemini CLI

```json
{
  "mcpServers": {
    "aso": {
      "command": "uv",
      "args": [
        "run",
        "python",
        "server.py"
      ],
      "cwd": "/path/to/aso-mcp-python",
      "env": {
        "ASO_MCP_PROXIES": "http://proxy1:8080,http://proxy2:8080"
      }
    }
  }
}
```

### How Proxy Rotation Works

1. On each request, a random proxy is selected from the pool
2. If the connection fails or Google blocks the request, the proxy is marked as failed and a different proxy is tried.
   Other errors, such as a missing app, are returned at once
3. A proxy that does not answer within 10 seconds has failed too
4. Failed proxies are avoided until all proxies have failed
5. When all proxies fail, the failed list resets and rotation starts over
6. Without proxies, or with only one, a request is repeated up to 2 times after a timeout, a lost connection
   or a server error, but not when Google blocks it
7. Credentials in proxy URLs are masked in logs for security

### Supported Proxy Formats

```
http://host:port
http://username:password@host:port
https://host:port
https://username:password@host:port
```

## Google Play Metadata Limits

| Field             | Character Limit |
|-------------------|-----------------|
| Title             | 30              |
| Short Description | 80              |
| Full Description  | 4000            |

## Supported Countries

The server supports all 247 countries of Google Play including:

| Region       | Countries                            |
|--------------|--------------------------------------|
| Americas     | US, CA, BR, MX, AR, CL, and more     |
| Europe       | GB, DE, FR, ES, IT, NL, PL, and more |
| Asia Pacific | JP, KR, CN, IN, AU, SG, and more     |
| Middle East  | SA, AE, IL, TR, and more             |

Use `get-google-play-countries-with-languages` to get the full mapping of countries to their supported languages.

## Development

### Project Structure

```
aso-mcp-python/
├── server.py                 # Main MCP server
├── play_client.py            # Retries, parallel calls and scraper clients
├── proxy.py                  # Proxy rotation manager
├── constants/
│   ├── google_play_constants.py  # Countries, languages, limits, enums
│   └── mcp_constants.py          # Server instructions
├── models/
│   ├── enums.py              # Names of collections, categories, sort orders, etc.
│   ├── google_play.py        # Compact data models of the results
│   └── metadata.py           # Validation models
├── tests/
│   ├── conftest.py           # Mocked scraper
│   ├── test_play_client.py   # Retries, proxies and parallel calls
│   └── test_server.py        # Tools
├── pyproject.toml            # Project configuration
├── pytest.ini                # Pytest configuration
└── README.md
```

### Dependencies

- `mcp[cli]` - Model Context Protocol SDK
- `play-store-scraper-ng` - Google Play Store scraper
- `httpx` - HTTP client

### Development Dependencies

- `pytest` - Testing framework
- `pytest-asyncio` - Async test support
- `pytest-mock` - Mocking support

### Running Tests

```bash
# Run all tests
uv run pytest

# Run with coverage
uv run pytest --cov=. --cov-report=html

# Run specific test file
uv run pytest tests/test_server.py

# Run specific test
uv run pytest tests/test_server.py::TestSearch::test_full

# Run with verbose output
uv run pytest -v
```

The test suite includes:
- Unit tests for all tools
- Mock-based tests (no actual API calls)
- Proxy rotation and failure scenarios
- Input validation tests
- Pagination tests for reviews

## License

MIT
