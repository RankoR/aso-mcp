from enum import StrEnum
from typing import Type

from google_play_scraper import Age, Category, Collection, DeviceType, ReviewSentiment, Sort


def _names_of(source: Type[StrEnum], name: str) -> Type[StrEnum]:
    """
    Create an enum with the names of a library enum as its values.

    The values of the library, such as "topselling_free", mean nothing to a client, and the
    reference tools list the names. Get the library member with `source[member]`.
    """

    class Names(StrEnum):
        @classmethod
        def _missing_(cls, value: object):
            # Clients may still send the values of the library
            return next((cls[item.name] for item in source if item.value == value), None)

    return Names(name, {item: item for item in source.__members__})


CollectionName = _names_of(Collection, "CollectionName")
CategoryName = _names_of(Category, "CategoryName")
AgeName = _names_of(Age, "AgeName")
ReviewSort = _names_of(Sort, "ReviewSort")
SentimentName = _names_of(ReviewSentiment, "SentimentName")
DeviceName = _names_of(DeviceType, "DeviceName")


class AppSection(StrEnum):
    """Parts of the app details that are large and not always needed"""
    DESCRIPTION = "DESCRIPTION"
    MEDIA = "MEDIA"
    DEVELOPER = "DEVELOPER"
    DATA_SAFETY = "DATA_SAFETY"
    PERMISSIONS = "PERMISSIONS"
    COUNTRIES = "COUNTRIES"
