from constants.google_play_constants import MAX_GOOGLE_PLAY_TITLE_LENGTH, MAX_GOOGLE_PLAY_SHORT_DESCRIPTION_LENGTH, \
    MAX_GOOGLE_PLAY_FULL_DESCRIPTION_LENGTH

MCP_SERVER_INSTRUCTIONS = f"""
This server provides tools for App Store Optimization (ASO) research in Google Play Store.

## Several Items

For more than one app, keyword or locale make one call of a bulk tool, not a call for each item:

- several apps: `google-play-apps`, not `google-play-app`
- one app in several countries or languages: `google-play-app-locales`, not `google-play-app`
- suggestions for several keywords: `google-play-suggest-bulk`, not `google-play-suggest`
- positions of apps for keywords: `google-play-keyword-rankings`, not `google-play-search`

An item that fails has an `error` in its place, and the other items are still returned.

## Reference Data

**Localization:**
- `get-google-play-languages()` - available language codes
- `get-google-play-countries()` - available country codes
- `get-google-play-countries-with-languages()` - main countries with their languages

**Enums for API calls:**
- `get-google-play-collections()` - collection types: TOP_FREE, TOP_PAID, GROSSING, TOP_NEW_FREE, TOP_NEW_PAID, TRENDING
- `get-google-play-categories()` - app categories: APPLICATION, GAME, GAME_ACTION, etc.
- `get-google-play-sort-orders()` - review sort orders: NEWEST, RATING, HELPFULNESS
- `get-google-play-age-filters()` - age filters: FIVE_UNDER, SIX_EIGHT, NINE_UP
- `get-google-play-rating-filters()` - rating filters: 1-5

## App Discovery

- `google-play-search(country, language, term, num?, price?, full?)` - search apps by keyword
  - `price`: "all", "free", or "paid"
- `google-play-list(country, language, collection, category, num?, age?, full?)` - browse charts
- `google-play-similar(country, language, app_id, num?, full?)` - similar apps, for example to find competitors
- `google-play-developer-apps(country, language, developer_id, num?, full?)` - apps of a developer

These lists are compact. `full` adds descriptions and media and makes them about 20 times larger, so prefer
`google-play-apps` for a few apps of interest.

## App Details

- `google-play-app(country, language, app_id, include?)` - get detailed app info
- `google-play-apps(country, language, app_ids, include?)` - the same for up to 50 apps in one call
- `google-play-app-locales(app_id, locales, include?)` - one app in up to 50 pairs of country and language
- `google-play-reviews(country, language, app_id, sort?, num?, filter_rating?, sentiment?, device_type?, app_version_code?, keyword?, continuation_token?, full?)` - get reviews with pagination

`include` adds large parts: DESCRIPTION, MEDIA, DEVELOPER, DATA_SAFETY, PERMISSIONS, COUNTRIES. The first three are
the default of `google-play-app`; the tools for several apps or locales add none by default.

Fields without a value are left out of all results.

## Keywords Research

- `google-play-suggest(country, language, keyword)` - get keyword suggestions
- `google-play-suggest-bulk(country, language, keywords)` - the same for up to 50 keywords
- `google-play-keyword-rankings(countries, language, app_ids, keywords, depth?)` - positions of apps in the search results

Pass a partial or a full keyword to get autocomplete suggestions. Example: "calc" → ["calculator", "calculator pro", ...]

## Metadata Validation

- `google-play-validate-title(title)` - max {MAX_GOOGLE_PLAY_TITLE_LENGTH} chars
- `google-play-validate-short-description(short_description)` - max {MAX_GOOGLE_PLAY_SHORT_DESCRIPTION_LENGTH} chars
- `google-play-validate-full-description(full_description)` - max {MAX_GOOGLE_PLAY_FULL_DESCRIPTION_LENGTH} chars
"""
