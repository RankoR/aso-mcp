import json
from datetime import datetime, timezone

import pytest
from google_play_scraper import (
    Age, AppNotFound, Category, Collection, DeviceType, ReviewSentiment, Sort,
)
from google_play_scraper.models import AppOverview, AppDetails, ChartRank, Review, Tag
from mcp.server.mcpserver.exceptions import ToolError

from constants.google_play_constants import (
    MAX_GOOGLE_PLAY_TITLE_LENGTH,
    MAX_GOOGLE_PLAY_SHORT_DESCRIPTION_LENGTH,
    MAX_GOOGLE_PLAY_FULL_DESCRIPTION_LENGTH,
)
from server import (
    mcp,
    get_google_play_languages,
    get_google_play_countries,
    get_google_play_countries_with_languages,
    get_google_play_collections,
    get_google_play_categories,
    get_google_play_sort_orders,
    get_google_play_age_filters,
    get_google_play_rating_filters,
    google_play_validate_title,
    google_play_validate_short_description,
    google_play_validate_full_description,
)

US = {"country": "us", "language": "en"}


async def call(tool, **arguments):
    """Call a tool the way a client does, so the names of the enums and the schemas are tested too"""
    result = (await mcp.call_tool(tool, arguments)).structured_content
    return result["result"] if result.keys() == {"result"} else result


def overview(app_id="com.example.app"):
    return AppOverview(
        app_id=app_id,
        title="Example App",
        icon="https://example.com/icon.png",
        developer="Example Dev",
        score=4.51234,
        price=0.0,
        free=True,
        installs="1,000+",
        genre="Tools",
        description="A long description",
        description_html="A <b>long</b> description",
        screenshots=["https://example.com/1.png"],
    )


def details(app_id="com.spotify.music"):
    return AppDetails(
        app_id=app_id,
        title="Spotify",
        developer="Spotify Ltd.",
        developer_id="123",
        summary="Music streaming app",
        description="Stream millions of songs",
        description_html="<p>Stream millions of songs</p>",
        recent_changes="Bug fixes",
        score=4.5,
        ratings=1000000,
        histogram={"5": 600000, "4": 200000, "3": 100000, "2": 50000, "1": 50000},
        icon="https://example.com/icon.png",
        screenshots=["https://example.com/1.png"],
        developer_email="support@spotify.com",
        countries=["us", "de"],
        chart_rank=ChartRank(rank=1, chart="top free music & audio"),
        tags=[Tag(name="Music", category=Category.MUSIC_AND_AUDIO)],
    )


def review():
    return Review(
        id="review123",
        user_name="John Doe",
        user_image="https://example.com/avatar.png",
        score=5,
        text="Love this app!",
        version="1.0.0",
        thumbs_up=10,
        device_type=DeviceType.TABLET,
    )


class TestSuggest:
    async def test_success(self, play, scraper):
        scraper.asuggest.return_value = ["photo editor", "photography"]
        assert await call("google-play-suggest", **US, keyword="photo") == ["photo editor", "photography"]
        scraper.asuggest.assert_awaited_once_with(term="photo", lang="en", country="us")

    async def test_bulk_keeps_order_and_errors(self, play, scraper):
        async def suggest(term, lang, country):
            if term == "bad":
                raise AppNotFound("nothing")
            return [] if term == "rare" else [f"{term} app"]

        scraper.asuggest.side_effect = suggest
        assert await call("google-play-suggest-bulk", **US, keywords=["photo", "bad", "rare"]) == [
            {"keyword": "photo", "suggestions": ["photo app"]},
            {"keyword": "bad", "error": "AppNotFound: nothing"},
            {"keyword": "rare", "suggestions": []},
        ]


class TestKeywordRankings:
    async def test_ranks_for_each_country_and_keyword(self, play, scraper):
        async def search(term, num, lang, country):
            if country == "de":
                raise AppNotFound("nothing")
            return [overview("a"), overview("b")] if term == "one" else [overview("b")]

        scraper.asearch.side_effect = search
        result = await call(
            "google-play-keyword-rankings",
            countries=["us", "de"], language="en", app_ids=["b", "a"], keywords=["one", "two"], depth=50,
        )
        assert result == [
            {"country": "us", "keyword": "one", "searched": 2, "ranks": {"b": 2, "a": 1}},
            {"country": "us", "keyword": "two", "searched": 1, "ranks": {"b": 1, "a": None}},
            {"country": "de", "keyword": "one", "error": "AppNotFound: nothing"},
            {"country": "de", "keyword": "two", "error": "AppNotFound: nothing"},
        ]
        assert {call.kwargs["num"] for call in scraper.asearch.await_args_list} == {50}

    async def test_too_many_searches(self, play, scraper):
        with pytest.raises(ToolError, match="21 keywords x 2 countries = 42"):
            await call(
                "google-play-keyword-rankings",
                countries=["us", "gb"], language="en", app_ids=["a"], keywords=["k"] * 21,
            )
        scraper.asearch.assert_not_awaited()


class TestSearch:
    async def test_compact_by_default(self, play, scraper):
        scraper.asearch.return_value = [overview()]
        assert await call("google-play-search", **US, term="example", num=10, price="free") == [{
            "app_id": "com.example.app",
            "title": "Example App",
            "developer": "Example Dev",
            "score": 4.51,
            "installs": "1,000+",
            "genre": "Tools",
            "price": 0.0,
            "free": True,
        }]
        scraper.asearch.assert_awaited_once_with(
            term="example", num=10, price="free", lang="en", country="us"
        )

    async def test_full(self, play, scraper):
        scraper.asearch.return_value = [overview()]
        (app,) = await call("google-play-search", **US, term="example", full=True)
        assert app["description"] == "A long description"
        assert app["screenshots"] == ["https://example.com/1.png"]
        assert "description_html" not in app

    async def test_text_content_is_compact_too(self, play, scraper):
        scraper.asearch.return_value = [overview()]
        result = await mcp.call_tool("google-play-search", {**US, "term": "example"})
        assert [json.loads(block.text) for block in result.content] == result.structured_content["result"]

    async def test_invalid_price(self, play):
        with pytest.raises(ToolError, match="Invalid price filter"):
            await call("google-play-search", **US, term="test", price="invalid")


class TestList:
    @pytest.mark.parametrize("collection, category, age", [
        ("TOP_NEW_FREE", "ANDROID_AUTO", "FIVE_UNDER"),
        # The values of the library, which were the only accepted ones before
        ("topselling_new_free", "ANDROID_AUTO_PROJECTED", "AGE_RANGE1"),
    ])
    async def test_accepts_names_and_values(self, play, scraper, collection, category, age):
        scraper.alist.return_value = [overview()]
        (app,) = await call("google-play-list", **US, collection=collection, category=category, age=age)
        assert app["app_id"] == "com.example.app"
        assert "description" not in app
        scraper.alist.assert_awaited_once_with(
            collection=Collection.TOP_NEW_FREE, category=Category.ANDROID_AUTO, age=Age.FIVE_UNDER,
            num=50, lang="en", country="us",
        )

    async def test_accepts_everything_that_the_reference_tools_list(self, play, scraper):
        scraper.alist.return_value = []
        for collection in await get_google_play_collections():
            await call("google-play-list", **US, collection=collection, category="GAME")
        for category in await get_google_play_categories():
            await call("google-play-list", **US, collection="TOP_FREE", category=category)
        for age in await get_google_play_age_filters():
            await call("google-play-list", **US, collection="TOP_FREE", category="FAMILY", age=age)

    async def test_unknown_collection(self, play):
        with pytest.raises(ToolError, match="'TOP_FREE'"):
            await call("google-play-list", **US, collection="BEST", category="GAME")


class TestRelatedApps:
    async def test_similar(self, play, scraper):
        scraper.asimilar.return_value = [overview()]
        (app,) = await call("google-play-similar", **US, app_id="com.spotify.music", num=5)
        assert app["app_id"] == "com.example.app"
        scraper.asimilar.assert_awaited_once_with(
            app_id="com.spotify.music", num=5, lang="en", country="us"
        )

    async def test_developer_apps(self, play, scraper):
        scraper.adeveloper_apps.return_value = [overview()]
        (app,) = await call("google-play-developer-apps", **US, developer_id="123")
        assert app["app_id"] == "com.example.app"
        scraper.adeveloper_apps.assert_awaited_once_with(
            developer_id="123", num=20, lang="en", country="us"
        )


class TestApp:
    async def test_default_sections(self, play, scraper):
        scraper.aapp.return_value = details()
        app = await call("google-play-app", **US, app_id="com.spotify.music")
        assert app["title"] == "Spotify"
        assert app["description"] == "Stream millions of songs"
        assert app["icon"] == "https://example.com/icon.png"
        assert app["developer_email"] == "support@spotify.com"
        assert app["chart_rank"] == {"rank": 1, "chart": "top free music & audio"}
        assert app["tags"] == ["Music"]
        assert not {"countries", "permissions", "description_html", "from_web_page"} & app.keys()

    async def test_requested_sections(self, play, scraper):
        scraper.aapp.return_value = details()
        app = await call(
            "google-play-app", **US, app_id="com.spotify.music", include=["COUNTRIES", "PERMISSIONS"]
        )
        assert app["countries"] == ["us", "de"]
        # An app without permissions is not the same as permissions that were not requested
        assert app["permissions"] == []
        assert not {"description", "icon", "developer_email"} & app.keys()

    async def test_dates_and_missing_numbers(self, play, scraper):
        released = datetime(2010, 10, 18, 20, 58, 53, tzinfo=timezone.utc)
        scraper.aapp.return_value = AppDetails(app_id="new", title="New", released_at=released)
        app = await call("google-play-app", **US, app_id="new")
        assert app["released_at"] == "2010-10-18T20:58:53Z"
        # Without ratings yet, which is not the same as zero
        assert not {"ratings", "reviews", "histogram", "max_installs"} & app.keys()

    async def test_missing_app(self, play, scraper):
        scraper.aapp.side_effect = AppNotFound("App not found: x")
        with pytest.raises(ToolError, match="App not found: x"):
            await call("google-play-app", **US, app_id="x")


class TestApps:
    async def test_error_takes_the_place_of_the_app(self, play, scraper):
        scraper.aapps.return_value = [details("a"), AppNotFound("App not found: b")]
        found, missing = await call("google-play-apps", **US, app_ids=["a", "b"])
        assert found["app_id"] == found["app"]["app_id"] == "a"
        assert "description" not in found["app"]
        assert missing == {"app_id": "b", "error": "AppNotFound: App not found: b"}

    async def test_too_many_apps(self, play):
        with pytest.raises(ToolError, match="at most 50"):
            await call("google-play-apps", **US, app_ids=["a"] * 51)

    async def test_locales(self, play, scraper):
        async def app(app_id, lang, country):
            if country == "ru":
                raise AppNotFound(f"App not found: {app_id}")
            return details(app_id)

        scraper.aapp.side_effect = app
        found, missing = await call(
            "google-play-app-locales",
            app_id="a",
            locales=[{"country": "de", "language": "de"}, {"country": "ru", "language": "ru"}],
        )
        assert (found["country"], found["language"], found["app"]["title"]) == ("de", "de", "Spotify")
        assert missing == {"country": "ru", "language": "ru", "error": "AppNotFound: App not found: a"}


class TestReviews:
    async def test_compact_by_default(self, play, scraper):
        scraper.areviews.return_value = ([review()], "next_token")
        assert await call("google-play-reviews", **US, app_id="com.example.app") == {
            "reviews": [{
                "score": 5,
                "text": "Love this app!",
                "version": "1.0.0",
                "device_type": "tablet",
                "thumbs_up": 10,
            }],
            "continuation_token": "next_token",
        }

    async def test_full(self, play, scraper):
        scraper.areviews.return_value = ([review()], None)
        result = await call("google-play-reviews", **US, app_id="com.example.app", full=True)
        assert result["reviews"][0]["id"] == "review123"
        assert result["reviews"][0]["user_name"] == "John Doe"
        assert "continuation_token" not in result

    async def test_passes_the_filters(self, play, scraper):
        scraper.areviews.return_value = ([], None)
        await call(
            "google-play-reviews", **US, app_id="com.example.app", sort="HELPFULNESS", num=20,
            filter_rating=2, continuation_token="token123", device_type="TABLET", keyword="crash",
        )
        scraper.areviews.assert_awaited_once_with(
            app_id="com.example.app", lang="en", country="us", sort=Sort.HELPFULNESS, num=20,
            pagination_token="token123", score=2, sentiment=None, device_type=DeviceType.TABLET,
            app_version_code=None, keyword="crash",
        )

    async def test_sentiment_and_version(self, play, scraper):
        scraper.areviews.return_value = ([], None)
        await call(
            "google-play-reviews", **US, app_id="com.example.app", sentiment="CRITICAL", app_version_code=42,
        )
        assert scraper.areviews.await_args.kwargs["sentiment"] is ReviewSentiment.CRITICAL
        assert scraper.areviews.await_args.kwargs["app_version_code"] == 42

    async def test_invalid_rating(self, play):
        with pytest.raises(ToolError, match="Invalid filter_rating"):
            await call("google-play-reviews", **US, app_id="com.example.app", filter_rating=6)


class TestReferenceData:
    @pytest.mark.asyncio
    async def test_get_google_play_languages(self):
        """Test getting supported languages"""
        result = await get_google_play_languages()
        assert isinstance(result, list)
        assert len(result) > 0
        assert "en" in result

    @pytest.mark.asyncio
    async def test_get_google_play_countries(self):
        """Test getting supported countries"""
        result = await get_google_play_countries()
        assert isinstance(result, list)
        assert len(result) > 0
        assert "us" in result
        assert "ae" in result
        assert len(result) == len(set(result))
        assert {item.country_code for item in await get_google_play_countries_with_languages()} <= set(result)

    @pytest.mark.asyncio
    async def test_get_google_play_countries_with_languages(self):
        """Test getting countries with languages"""
        result = await get_google_play_countries_with_languages()
        assert isinstance(result, list)
        assert len(result) > 0
        assert result[0].country_code is not None
        assert len(result[0].language_codes) > 0

    @pytest.mark.asyncio
    async def test_get_google_play_collections(self):
        """Test getting available collections"""
        result = await get_google_play_collections()
        assert isinstance(result, list)
        assert "TOP_FREE" in result
        assert "TOP_PAID" in result
        assert "GROSSING" in result
        assert "TRENDING" in result

    @pytest.mark.asyncio
    async def test_get_google_play_categories(self):
        """Test getting available categories"""
        result = await get_google_play_categories()
        assert isinstance(result, list)
        assert len(result) > 0
        assert "GAME" in result
        assert "APPLICATION" in result

    @pytest.mark.asyncio
    async def test_get_google_play_sort_orders(self):
        """Test getting available sort orders"""
        result = await get_google_play_sort_orders()
        assert isinstance(result, list)
        assert result == ["NEWEST", "RATING", "HELPFULNESS"]

    @pytest.mark.asyncio
    async def test_get_google_play_age_filters(self):
        """Test getting available age filters"""
        result = await get_google_play_age_filters()
        assert isinstance(result, list)
        assert "FIVE_UNDER" in result
        assert "SIX_EIGHT" in result
        assert "NINE_UP" in result

    @pytest.mark.asyncio
    async def test_get_google_play_rating_filters(self):
        """Test getting available rating filters"""
        result = await get_google_play_rating_filters()
        assert result == [1, 2, 3, 4, 5]


class TestValidation:
    @pytest.mark.asyncio
    async def test_validate_title_valid(self):
        """Test title validation with valid input"""
        result = await google_play_validate_title("My App")
        assert result.is_valid is True
        assert result.length == 6
        assert len(result.errors) == 0

    @pytest.mark.asyncio
    async def test_validate_title_too_long(self):
        """Test title validation with too long input"""
        long_title = "a" * (MAX_GOOGLE_PLAY_TITLE_LENGTH + 1)
        result = await google_play_validate_title(long_title)
        assert result.is_valid is False
        assert result.length == MAX_GOOGLE_PLAY_TITLE_LENGTH + 1
        assert len(result.errors) == 1

    @pytest.mark.asyncio
    async def test_validate_short_description_valid(self):
        """Test short description validation with valid input"""
        result = await google_play_validate_short_description("A great app")
        assert result.is_valid is True
        assert len(result.errors) == 0

    @pytest.mark.asyncio
    async def test_validate_short_description_too_long(self):
        """Test short description validation with too long input"""
        long_desc = "a" * (MAX_GOOGLE_PLAY_SHORT_DESCRIPTION_LENGTH + 1)
        result = await google_play_validate_short_description(long_desc)
        assert result.is_valid is False
        assert len(result.errors) == 1

    @pytest.mark.asyncio
    async def test_validate_full_description_valid(self):
        """Test full description validation with valid input"""
        desc = "This is a full description of my app."
        result = await google_play_validate_full_description(desc)
        assert result.is_valid is True
        assert len(result.errors) == 0

    @pytest.mark.asyncio
    async def test_validate_full_description_too_long(self):
        """Test full description validation with too long input"""
        long_desc = "a" * (MAX_GOOGLE_PLAY_FULL_DESCRIPTION_LENGTH + 1)
        result = await google_play_validate_full_description(long_desc)
        assert result.is_valid is False
        assert len(result.errors) == 1


class TestMcpRegistration:
    """Guards the MCPServer wiring."""

    async def test_all_tools_registered_with_schemas(self):
        tools = await mcp.list_tools()
        names = {t.name for t in tools}
        assert "google-play-search" in names
        assert "google-play-validate-title" in names
        assert len(names) == 22
        for t in tools:
            assert t.description, f"{t.name} has no description"
            assert t.input_schema, f"{t.name} has no input schema"

    @pytest.mark.parametrize("single, bulk", [
        ("google-play-app", "google-play-apps"),
        ("google-play-app", "google-play-app-locales"),
        ("google-play-suggest", "google-play-suggest-bulk"),
        ("google-play-search", "google-play-keyword-rankings"),
    ])
    async def test_single_tools_point_to_the_bulk_tools(self, single, bulk):
        descriptions = {tool.name: tool.description for tool in await mcp.list_tools()}
        assert bulk in descriptions[single].replace(",", "").split()
        assert f"`{bulk}`, not `{single}`" in mcp.instructions

    async def test_instructions_fit_the_limit_of_claude_code(self):
        # Claude Code cuts longer instructions
        assert len(mcp.instructions) <= 4096

    async def test_instructions_name_every_tool(self):
        for tool in await mcp.list_tools():
            assert f"`{tool.name}(" in mcp.instructions
