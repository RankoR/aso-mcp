from unittest.mock import create_autospec

import pytest
from google_play_scraper import GooglePlayClient

from play_client import PlayClient
from proxy import ProxyManager


@pytest.fixture
def scraper():
    """Scraper client without network. Its methods accept only the arguments of the real ones."""
    return create_autospec(GooglePlayClient, instance=True)


@pytest.fixture
def play(monkeypatch, scraper):
    """Make the tools use the mocked scraper and no proxies"""
    monkeypatch.delenv("ASO_MCP_PROXIES", raising=False)
    client = PlayClient(ProxyManager())
    monkeypatch.setattr(
        "play_client.GooglePlayClient", create_autospec(GooglePlayClient, return_value=scraper)
    )
    monkeypatch.setattr("server.play_client", client)
    return client
