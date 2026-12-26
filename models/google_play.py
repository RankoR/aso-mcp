from datetime import datetime
from typing import Annotated, Any, Collection, Dict, List, Optional

from google_play_scraper import AppDetails, AppOverview, ChartRank, GooglePlayError, Review, Sale
from pydantic import AfterValidator, BaseModel, ConfigDict, model_serializer

from models.enums import AppSection

Score = Annotated[float, AfterValidator(lambda value: round(value, 2))]


class GooglePlayCountryWithLanguages(BaseModel):
    country_code: str
    language_codes: List[str]


def _simplify_schema(schema: Dict[str, Any]) -> None:
    """
    Describe an optional field by its type only, without null, default and title.

    A field without a value is never sent, so this is exact. Clients can load the schemas of all
    tools at the start, and the short form is about half as long.
    """
    for field in schema["properties"].values():
        types = [item for item in field.pop("anyOf", []) if item != {"type": "null"}]
        if len(types) == 1:
            field.update(types[0])
        elif types:
            field["anyOf"] = types
        field.pop("title", None)
        field.pop("default", None)


class CompactModel(BaseModel):
    """Leaves out the fields without a value, because each one costs the client tokens"""
    model_config = ConfigDict(json_schema_extra=_simplify_schema)

    @model_serializer(mode="wrap")
    def _drop_none(self, handler) -> Dict[str, Any]:
        return {name: value for name, value in handler(self).items() if value is not None}


class AppListing(CompactModel):
    """App in search results, charts and other lists"""
    app_id: str
    title: str
    developer: Optional[str] = None
    score: Optional[Score] = None
    installs: Optional[str] = None
    genre: Optional[str] = None
    content_rating: Optional[str] = None
    price: Optional[float] = None
    currency: Optional[str] = None
    free: Optional[bool] = None
    sale: Optional[Sale] = None
    in_app_price_range: Optional[str] = None
    in_play_pass: Optional[bool] = None
    # Only in the full form
    description: Optional[str] = None
    icon: Optional[str] = None
    header_image: Optional[str] = None
    screenshots: Optional[List[str]] = None
    video: Optional[str] = None

    @classmethod
    def from_overview(cls, app: AppOverview, full: bool = False) -> "AppListing":
        hidden = set() if full else {"description", "icon", "header_image", "screenshots", "video"}
        return cls.model_validate(app.model_dump(mode="json", include=cls.model_fields.keys() - hidden))


class AppInfo(CompactModel):
    """Details of an app"""
    app_id: str
    title: str
    summary: Optional[str] = None
    developer: Optional[str] = None
    developer_id: Optional[str] = None
    genre: Optional[str] = None
    genre_id: Optional[str] = None
    tags: Optional[List[str]] = None
    score: Optional[Score] = None
    ratings: Optional[int] = None
    reviews: Optional[int] = None
    histogram: Optional[Dict[str, int]] = None
    installs: Optional[str] = None
    max_installs: Optional[int] = None
    chart_rank: Optional[ChartRank] = None
    price: Optional[float] = None
    currency: Optional[str] = None
    free: Optional[bool] = None
    sale: Optional[Sale] = None
    offers_iap: Optional[bool] = None
    in_app_price_range: Optional[str] = None
    in_play_pass: Optional[bool] = None
    contains_ads: Optional[bool] = None
    availability: Optional[str] = None
    content_rating: Optional[str] = None
    children: Optional[Dict[str, Any]] = None
    released: Optional[str] = None
    released_at: Optional[datetime] = None
    updated: Optional[datetime] = None
    version: Optional[str] = None
    android_version: Optional[str] = None
    target_sdk: Optional[int] = None
    min_sdk: Optional[int] = None
    # Set when Google refused the details call, so some of the details are missing
    from_web_page: Optional[bool] = None
    # Section DESCRIPTION
    description: Optional[str] = None
    description_translation: Optional[Dict[str, Any]] = None
    recent_changes: Optional[str] = None
    # Section MEDIA
    icon: Optional[str] = None
    header_image: Optional[str] = None
    screenshots: Optional[List[str]] = None
    video: Optional[str] = None
    # Section DEVELOPER
    developer_email: Optional[str] = None
    developer_website: Optional[str] = None
    developer_address: Optional[str] = None
    developer_phone: Optional[str] = None
    developer_legal: Optional[Dict[str, Any]] = None
    privacy_policy: Optional[str] = None
    # Sections with one field
    data_safety: Optional[Dict[str, Any]] = None
    permissions: Optional[List[Dict[str, Any]]] = None
    countries: Optional[List[str]] = None

    @classmethod
    def from_details(cls, app: AppDetails, sections: Collection[AppSection] = ()) -> "AppInfo":
        hidden = {
            field for section, fields in APP_SECTION_FIELDS.items() if section not in sections
            for field in fields
        }
        data = app.model_dump(
            mode="json",
            include=cls.model_fields.keys() - hidden,
            exclude={"description_translation": {"original_description_html"}},
        )
        data["tags"] = [tag.name for tag in app.tags] or None
        data["from_web_page"] = app.from_web_page or None
        return cls.model_validate(data)


APP_SECTION_FIELDS = {
    AppSection.DESCRIPTION: ("description", "description_translation", "recent_changes"),
    AppSection.MEDIA: ("icon", "header_image", "screenshots", "video"),
    AppSection.DEVELOPER: (
        "developer_email", "developer_website", "developer_address", "developer_phone",
        "developer_legal", "privacy_policy",
    ),
    AppSection.DATA_SAFETY: ("data_safety",),
    AppSection.PERMISSIONS: ("permissions",),
    AppSection.COUNTRIES: ("countries",),
}


def describe_error(error: GooglePlayError) -> str:
    return f"{type(error).__name__}: {error}"


class AppResult(CompactModel):
    """Details of one of several apps, or the reason why there are none"""
    app_id: str
    app: Optional[AppInfo] = None
    error: Optional[str] = None


class Locale(BaseModel):
    country: str
    language: str


class LocaleResult(CompactModel):
    """Details of an app in one country and language, or the reason why there are none"""
    country: str
    language: str
    app: Optional[AppInfo] = None
    error: Optional[str] = None


class KeywordRanking(CompactModel):
    """Positions of apps in the search results for a keyword in one country"""
    country: str
    keyword: str
    # Number of results that were checked
    searched: Optional[int] = None
    # Position from 1 for each app ID, or null for an app that is not in these results
    ranks: Optional[Dict[str, Optional[int]]] = None
    error: Optional[str] = None


class KeywordSuggestions(CompactModel):
    keyword: str
    suggestions: Optional[List[str]] = None
    error: Optional[str] = None


class ReviewInfo(CompactModel):
    score: int
    date: Optional[datetime] = None
    title: Optional[str] = None
    text: Optional[str] = None
    version: Optional[str] = None
    device_type: Optional[str] = None
    thumbs_up: int = 0
    edited: Optional[bool] = None
    reply_text: Optional[str] = None
    reply_date: Optional[datetime] = None
    # Only in the full form
    id: Optional[str] = None
    user_name: Optional[str] = None
    user_image: Optional[str] = None
    reply_author: Optional[str] = None
    answers: Optional[List[Dict[str, Any]]] = None

    @classmethod
    def from_review(cls, review: Review, full: bool = False) -> "ReviewInfo":
        hidden = set() if full else {"id", "user_name", "user_image", "reply_author", "answers"}
        data = review.model_dump(mode="json", include=cls.model_fields.keys() - hidden)
        data["edited"] = review.edited or None
        return cls.model_validate(data)


class ReviewsResponse(CompactModel):
    """Response from reviews endpoint including pagination token"""
    reviews: List[ReviewInfo]
    continuation_token: Optional[str] = None
