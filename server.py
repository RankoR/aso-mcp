import logging
from typing import Annotated, List, Optional

from google_play_scraper import (
    Age, Category, Collection, DeviceType, GooglePlayError, ReviewSentiment, Sort,
)
from mcp.server.mcpserver import MCPServer
from pydantic import Field

from constants.google_play_constants import (
    GOOGLE_PLAY_COUNTRIES,
    GOOGLE_PLAY_LANGUAGES,
    GOOGLE_PLAY_COUNTRIES_WITH_LANGUAGES,
    MAX_GOOGLE_PLAY_TITLE_LENGTH,
    MAX_GOOGLE_PLAY_SHORT_DESCRIPTION_LENGTH,
    MAX_GOOGLE_PLAY_FULL_DESCRIPTION_LENGTH,
)
from constants.mcp_constants import MCP_SERVER_INSTRUCTIONS
from models.enums import (
    AgeName, AppSection, CategoryName, CollectionName, DeviceName, ReviewSort, SentimentName,
)
from models.google_play import (
    AppInfo, AppListing, AppResult, GooglePlayCountryWithLanguages, KeywordRanking,
    KeywordSuggestions, Locale, LocaleResult, ReviewInfo, ReviewsResponse, describe_error,
)
from models.metadata import MetadataValidationResult, MetadataValidationError
from play_client import play_client

mcp = MCPServer(
    name="aso",
    instructions=MCP_SERVER_INSTRUCTIONS,
)

logging.basicConfig(
    level=logging.DEBUG,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(),
    ]
)
logging.getLogger('asyncio').setLevel(logging.WARNING)

logger = logging.getLogger(__name__)


# Searches in one call of google-play-keyword-rankings. More could exceed the timeout of a client.
MAX_RANKING_SEARCHES = 40

Full = Annotated[bool, Field(description="Add descriptions, icons, screenshots and videos (about 20 times larger)")]
Sections = Annotated[List[AppSection], Field(description="Large parts of the details to add")]


@mcp.tool(
    name="get-google-play-languages",
    description="Get list of language codes supported by Google Play",
    structured_output=True,
)
async def get_google_play_languages() -> List[str]:
    return GOOGLE_PLAY_LANGUAGES


@mcp.tool(
    name="get-google-play-countries",
    description="Get list of country codes supported by Google Play",
    structured_output=True,
)
async def get_google_play_countries() -> List[str]:
    """
    Get a list of country codes supported by Google Play
    :return:
    """
    return GOOGLE_PLAY_COUNTRIES


@mcp.tool(
    name="get-google-play-countries-with-languages",
    description="Get list of country codes mapped with a list of languages in these countries supported by Google Play",
    structured_output=True,
)
async def get_google_play_countries_with_languages() -> List[GooglePlayCountryWithLanguages]:
    """
    Get a list of country codes mapped with a list of languages in these countries supported by Google Play
    :return: A list of country codes with languages codes
    """
    return GOOGLE_PLAY_COUNTRIES_WITH_LANGUAGES


@mcp.tool(
    name="get-google-play-collections",
    description="Get list of collection types for browsing Google Play Store (TOP_FREE, TRENDING, etc.)",
    structured_output=True,
)
async def get_google_play_collections() -> List[str]:
    """Get list of available collection types for browsing"""
    return list(CollectionName)


@mcp.tool(
    name="get-google-play-categories",
    description="Get list of app categories in Google Play Store",
    structured_output=True,
)
async def get_google_play_categories() -> List[str]:
    """Get list of available app categories"""
    return list(CategoryName)


@mcp.tool(
    name="get-google-play-sort-orders",
    description="Get list of sort orders for reviews (NEWEST, RATING, HELPFULNESS)",
    structured_output=True,
)
async def get_google_play_sort_orders() -> List[str]:
    """Get list of available sort orders for reviews"""
    return list(ReviewSort)


@mcp.tool(
    name="get-google-play-age-filters",
    description="Get list of age filters for browsing (FIVE_UNDER, SIX_EIGHT, NINE_UP)",
    structured_output=True,
)
async def get_google_play_age_filters() -> List[str]:
    """Get list of available age filters for browsing"""
    return list(AgeName)


@mcp.tool(
    name="get-google-play-rating-filters",
    description="Get list of valid rating filters for reviews (1-5)",
    structured_output=True,
)
async def get_google_play_rating_filters() -> List[int]:
    """Get list of valid rating filters for reviews"""
    return [1, 2, 3, 4, 5]


@mcp.tool(
    name="google-play-suggest",
    description="Get keywords suggestions for the given keyword in Google Play Store. "
                "For more than one keyword use google-play-suggest-bulk",
    structured_output=True
)
async def google_play_suggest(country: str, language: str, keyword: str) -> List[str]:
    """
    Get keywords suggestions for the given keyword in Google Play Store.
    :param country: Country code
    :param language: Language code
    :param keyword: Keyword to get suggestions for
    :return: A list of keywords suggestions
    """
    return await play_client.call(
        lambda client: client.asuggest(term=keyword, lang=language, country=country)
    )


@mcp.tool(
    name="google-play-suggest-bulk",
    description="Get keywords suggestions for several keywords at once",
    structured_output=True
)
async def google_play_suggest_bulk(
        country: str,
        language: str,
        keywords: Annotated[List[str], Field(min_length=1, max_length=50)],
) -> List[KeywordSuggestions]:
    """
    Get keywords suggestions for several keywords.
    :param country: Country code
    :param language: Language code
    :param keywords: Keywords to get suggestions for
    :return: Suggestions or an error for each keyword, in the same order
    """
    answers = await play_client.call_all(
        lambda client, keyword=keyword: client.asuggest(term=keyword, lang=language, country=country)
        for keyword in keywords
    )
    return [
        KeywordSuggestions(keyword=keyword, error=describe_error(answer))
        if isinstance(answer, GooglePlayError)
        else KeywordSuggestions(keyword=keyword, suggestions=answer)
        for keyword, answer in zip(keywords, answers)
    ]


@mcp.tool(
    name="google-play-keyword-rankings",
    description="Get the positions of apps in the search results for several keywords, in one or more countries. "
                f"At most {MAX_RANKING_SEARCHES} searches (keywords x countries) in one call",
    structured_output=True
)
async def google_play_keyword_rankings(
        countries: Annotated[List[str], Field(min_length=1)],
        language: str,
        app_ids: Annotated[List[str], Field(min_length=1, max_length=20)],
        keywords: Annotated[List[str], Field(min_length=1)],
        depth: Annotated[int, Field(ge=1, le=250, description="Number of search results to check")] = 100,
) -> List[KeywordRanking]:
    """
    Get the positions of apps in the search results for several keywords.
    :param countries: Country codes
    :param language: Language code
    :param app_ids: App package IDs, for example of an app and its competitors
    :param keywords: Search terms
    :param depth: Number of search results to check (default: 100)
    :return: Positions or an error for each country and keyword
    """
    searches = [(country, keyword) for country in countries for keyword in keywords]
    if len(searches) > MAX_RANKING_SEARCHES:
        raise ValueError(
            f"Too many searches: {len(keywords)} keywords x {len(countries)} countries = {len(searches)}. "
            f"The maximum is {MAX_RANKING_SEARCHES}, so split them into several calls"
        )

    answers = await play_client.call_all(
        lambda client, country=country, keyword=keyword: client.asearch(
            term=keyword, num=depth, lang=language, country=country
        )
        for country, keyword in searches
    )

    rankings = []
    for (country, keyword), answer in zip(searches, answers):
        if isinstance(answer, GooglePlayError):
            rankings.append(KeywordRanking(country=country, keyword=keyword, error=describe_error(answer)))
            continue
        positions = {app.app_id: position for position, app in enumerate(answer, start=1)}
        rankings.append(KeywordRanking(
            country=country,
            keyword=keyword,
            searched=len(answer),
            ranks={app_id: positions.get(app_id) for app_id in app_ids},
        ))
    return rankings


@mcp.tool(
    name="google-play-search",
    description="Search for apps in Google Play Store. "
                "To find the positions of known apps use google-play-keyword-rankings",
    structured_output=True
)
async def google_play_search(
        country: str,
        language: str,
        term: str,
        num: int = 20,
        price: str = "all",
        full: Full = False
) -> List[AppListing]:
    """
    Search for apps in Google Play Store.
    :param country: Country code
    :param language: Language code
    :param term: Search term
    :param num: Number of results to return, at most about 250 (default: 20)
    :param price: Price filter - "all", "free", or "paid" (default: "all")
    :param full: Whether to add descriptions and media
    :return: A list of app overviews
    """
    valid_prices = ["all", "free", "paid"]
    if price not in valid_prices:
        raise ValueError(f"Invalid price filter: {price}. Must be one of: {', '.join(valid_prices)}")

    apps = await play_client.call(
        lambda client: client.asearch(term=term, num=num, price=price, lang=language, country=country)
    )
    return [AppListing.from_overview(app, full) for app in apps]


@mcp.tool(
    name="google-play-list",
    description="Browse Google Play Store charts (top free, top paid, grossing, new, trending) by category",
    structured_output=True
)
async def google_play_list(
        country: str,
        language: str,
        collection: CollectionName,
        category: CategoryName,
        num: int = 50,
        age: Optional[AgeName] = None,
        full: Full = False
) -> List[AppListing]:
    """
    Browse Google Play Store collections by category.
    :param country: Country code
    :param language: Language code
    :param collection: Collection type (e.g., TOP_FREE, GROSSING, TRENDING)
    :param category: Category (e.g., APPLICATION, GAME_ACTION, PRODUCTIVITY)
    :param num: Number of results to return, at most 200 (default: 50)
    :param age: Optional age filter for the FAMILY categories (FIVE_UNDER, SIX_EIGHT, NINE_UP)
    :param full: Whether to add descriptions and media
    :return: A list of app overviews
    """
    apps = await play_client.call(
        lambda client: client.alist(
            collection=Collection[collection],
            category=Category[category],
            age=Age[age] if age else None,
            num=num,
            lang=language,
            country=country
        )
    )
    return [AppListing.from_overview(app, full) for app in apps]


@mcp.tool(
    name="google-play-similar",
    description="Get the apps that Google Play shows as similar to an app, for example to find its competitors",
    structured_output=True
)
async def google_play_similar(
        country: str,
        language: str,
        app_id: str,
        num: int = 20,
        full: Full = False
) -> List[AppListing]:
    """
    Get apps that are similar to an app.
    :param country: Country code
    :param language: Language code
    :param app_id: App package ID (e.g., "com.spotify.music")
    :param num: Number of results to return (default: 20)
    :param full: Whether to add descriptions and media
    :return: A list of app overviews
    """
    apps = await play_client.call(
        lambda client: client.asimilar(app_id=app_id, num=num, lang=language, country=country)
    )
    return [AppListing.from_overview(app, full) for app in apps]


@mcp.tool(
    name="google-play-developer-apps",
    description="Get the apps of a developer",
    structured_output=True
)
async def google_play_developer_apps(
        country: str,
        language: str,
        developer_id: Annotated[str, Field(description="Numeric `developer_id` from google-play-app")],
        num: int = 20,
        full: Full = False
) -> List[AppListing]:
    """
    Get the apps of a developer.
    :param country: Country code
    :param language: Language code
    :param developer_id: Numeric ID of the developer
    :param num: Number of results to return, at most about 150 (default: 20)
    :param full: Whether to add descriptions and media
    :return: A list of app overviews, empty for an unknown ID
    """
    apps = await play_client.call(
        lambda client: client.adeveloper_apps(
            developer_id=developer_id, num=num, lang=language, country=country
        )
    )
    return [AppListing.from_overview(app, full) for app in apps]


@mcp.tool(
    name="google-play-app",
    description="Get detailed information about a specific app. For more than one app use google-play-apps, "
                "and for more than one country or language google-play-app-locales",
    structured_output=True
)
async def google_play_app(
        country: str,
        language: str,
        app_id: str,
        include: Sections = [AppSection.DESCRIPTION, AppSection.MEDIA, AppSection.DEVELOPER]
) -> AppInfo:
    """
    Get detailed information about a specific app.
    :param country: Country code
    :param language: Language code
    :param app_id: App package ID (e.g., "com.spotify.music")
    :param include: Large parts of the details to add
    :return: Detailed app information
    """
    app = await play_client.call(
        lambda client: client.aapp(app_id=app_id, lang=language, country=country)
    )
    return AppInfo.from_details(app, include)


@mcp.tool(
    name="google-play-apps",
    description="Get detailed information about several apps at once, for example to compare competitors",
    structured_output=True
)
async def google_play_apps(
        country: str,
        language: str,
        app_ids: Annotated[List[str], Field(min_length=1, max_length=50)],
        include: Sections = []
) -> List[AppResult]:
    """
    Get detailed information about several apps.
    :param country: Country code
    :param language: Language code
    :param app_ids: App package IDs
    :param include: Large parts of the details to add
    :return: Details or an error for each app, in the same order
    """
    answers = await play_client.apps(app_ids, country=country, language=language)
    return [
        AppResult(app_id=app_id, error=describe_error(answer))
        if isinstance(answer, GooglePlayError)
        else AppResult(app_id=app_id, app=AppInfo.from_details(answer, include))
        for app_id, answer in zip(app_ids, answers)
    ]


@mcp.tool(
    name="google-play-app-locales",
    description="Get detailed information about one app in several countries and languages, "
                "for example to compare its localized titles and its scores. "
                "`chart_rank` can be from a different chart in each country, and `ratings` is worldwide",
    structured_output=True
)
async def google_play_app_locales(
        app_id: str,
        locales: Annotated[List[Locale], Field(min_length=1, max_length=50)],
        include: Sections = []
) -> List[LocaleResult]:
    """
    Get detailed information about one app in several countries and languages.
    :param app_id: App package ID (e.g., "com.spotify.music")
    :param locales: Pairs of a country code and a language code
    :param include: Large parts of the details to add
    :return: Details or an error for each locale, in the same order
    """
    answers = await play_client.call_all(
        lambda client, locale=locale: client.aapp(
            app_id=app_id, lang=locale.language, country=locale.country
        )
        for locale in locales
    )
    return [
        LocaleResult(country=locale.country, language=locale.language, error=describe_error(answer))
        if isinstance(answer, GooglePlayError)
        else LocaleResult(
            country=locale.country, language=locale.language, app=AppInfo.from_details(answer, include)
        )
        for locale, answer in zip(locales, answers)
    ]


@mcp.tool(
    name="google-play-reviews",
    description="Get user reviews for a specific app with filters and pagination support",
    structured_output=True
)
async def google_play_reviews(
        country: str,
        language: str,
        app_id: str,
        sort: ReviewSort = ReviewSort.NEWEST,
        num: Annotated[int, Field(ge=1, le=4500)] = 100,
        filter_rating: Optional[int] = None,
        continuation_token: Annotated[
            Optional[str], Field(description="Repeat the same sort and filters with it")
        ] = None,
        sentiment: Annotated[
            Optional[SentimentName], Field(description="Not together with filter_rating")
        ] = None,
        device_type: Optional[DeviceName] = None,
        app_version_code: Annotated[
            Optional[int], Field(description="versionCode of a build, not the version name")
        ] = None,
        keyword: Annotated[
            Optional[str],
            Field(description="Only for the country us, and not with the sort RATING or app_version_code"),
        ] = None,
        full: Annotated[
            bool, Field(description="Add review IDs, user names and images, and answers to questions of Google")
        ] = False
) -> ReviewsResponse:
    """
    Get user reviews for a specific app.
    :param country: Country code
    :param language: Language code
    :param app_id: App package ID (e.g., "com.spotify.music")
    :param sort: Sort order (NEWEST, RATING, HELPFULNESS)
    :param num: Number of reviews to return (default: 100)
    :param filter_rating: Optional filter by rating (1-5)
    :param continuation_token: Optional token for pagination
    :param sentiment: Optional filter by the opinion that Google detected
    :param device_type: Optional filter by the device of the reviewer
    :param app_version_code: Optional filter by the build of the app
    :param keyword: Optional filter by a word or phrase
    :param full: Whether to add the fields about the reviewer
    :return: Reviews and pagination token
    """
    if filter_rating is not None and (filter_rating < 1 or filter_rating > 5):
        raise ValueError(f"Invalid filter_rating: {filter_rating}. Must be between 1 and 5")

    reviews, next_token = await play_client.call(
        lambda client: client.areviews(
            app_id=app_id,
            lang=language,
            country=country,
            sort=Sort[sort],
            num=num,
            pagination_token=continuation_token,
            score=filter_rating,
            sentiment=ReviewSentiment[sentiment] if sentiment else None,
            device_type=DeviceType[device_type] if device_type else None,
            app_version_code=app_version_code,
            keyword=keyword,
        )
    )
    return ReviewsResponse(
        reviews=[ReviewInfo.from_review(review, full) for review in reviews],
        continuation_token=next_token,
    )


@mcp.tool(
    name="google-play-validate-title",
    description="Validate title for Google Play Store",
    structured_output=True
)
async def google_play_validate_title(title: str) -> MetadataValidationResult:
    """
    Validate title for Google Play Store.
    :param title: Title to validate
    :return: A validation result
    """
    length = len(title)
    errors = []

    if length > MAX_GOOGLE_PLAY_TITLE_LENGTH:
        errors.append(
            MetadataValidationError(
                message=f"Title length should be no more than {MAX_GOOGLE_PLAY_TITLE_LENGTH} characters. Current length: {length} characters"
            )
        )

    return MetadataValidationResult(length=length, is_valid=len(errors) == 0, errors=errors)


@mcp.tool(
    name="google-play-validate-short-description",
    description="Validate short description for Google Play Store",
    structured_output=True
)
async def google_play_validate_short_description(short_description: str) -> MetadataValidationResult:
    """
    Validate a short description for Google Play Store.
    :param short_description: Short description to validate
    :return: A validation result
    """
    length = len(short_description)
    errors = []

    if length > MAX_GOOGLE_PLAY_SHORT_DESCRIPTION_LENGTH:
        errors.append(
            MetadataValidationError(
                message=f"Short description length should be no more than {MAX_GOOGLE_PLAY_SHORT_DESCRIPTION_LENGTH} characters. Current length: {length} characters"
            )
        )

    return MetadataValidationResult(length=length, is_valid=len(errors) == 0, errors=errors)


@mcp.tool(
    name="google-play-validate-full-description",
    description="Validate full description for Google Play Store",
    structured_output=True
)
async def google_play_validate_full_description(full_description: str) -> MetadataValidationResult:
    """
    Validate a full description for Google Play Store.
    :param full_description: Full description to validate
    :return: A validation result
    """
    length = len(full_description)
    errors = []

    if length > MAX_GOOGLE_PLAY_FULL_DESCRIPTION_LENGTH:
        errors.append(
            MetadataValidationError(
                message=f"Full description length should be no more than {MAX_GOOGLE_PLAY_FULL_DESCRIPTION_LENGTH} characters. Current length: {length} characters"
            )
        )

    return MetadataValidationResult(length=length, is_valid=len(errors) == 0, errors=errors)


def main():
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
