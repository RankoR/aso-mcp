import asyncio
from unittest.mock import create_autospec

import pytest
from google_play_scraper import (
    AppDetails, AppNotFound, GooglePlayClient, HttpStatusError, NetworkError, ParsingError,
    QuotaExceeded,
)

from play_client import MAX_PARALLEL_CALLS, RETRIES, TIMEOUT, PlayClient
from proxy import ProxyManager

PROXIES = ["http://a:1", "http://b:1", "http://c:1"]


class Pool:
    """PlayClient with one mocked scraper for each proxy"""

    def __init__(self, monkeypatch, proxies):
        monkeypatch.setenv("ASO_MCP_PROXIES", ",".join(proxies))
        self.created = []
        self.options = []
        self.scrapers = {
            proxy: create_autospec(GooglePlayClient, instance=True) for proxy in proxies or [None]
        }
        # Accepts only the options of the real client
        monkeypatch.setattr(
            "play_client.GooglePlayClient", create_autospec(GooglePlayClient, side_effect=self._create)
        )
        # Use the proxies in the configured order
        monkeypatch.setattr("proxy.random.choice", lambda items: items[0])
        self.manager = ProxyManager()
        self.client = PlayClient(self.manager)

    def _create(self, proxies=None, **options):
        key = proxies["https"] if proxies else None
        self.created.append(key)
        self.options.append(options)
        return self.scrapers[key]

    async def suggest(self):
        return await self.client.call(lambda client: client.asuggest(term="a"))


@pytest.fixture
def pool(monkeypatch):
    return lambda proxies=(): Pool(monkeypatch, list(proxies))


def app(app_id):
    return AppDetails(app_id=app_id, title=app_id)


class TestCall:
    async def test_reuses_the_client(self, pool):
        p = pool()
        p.scrapers[None].asuggest.return_value = ["x"]
        assert await p.suggest() == ["x"]
        assert await p.suggest() == ["x"]
        assert p.created == [None]

    async def test_without_proxies_calls_the_scraper_once(self, pool):
        p = pool()
        p.scrapers[None].asuggest.side_effect = NetworkError("lost")
        with pytest.raises(NetworkError):
            await p.suggest()
        assert p.scrapers[None].asuggest.await_count == 1

    @pytest.mark.parametrize("proxies, retries", [
        ([], RETRIES), (PROXIES[:1], RETRIES), (PROXIES, 0),
    ])
    async def test_repeats_a_request_only_without_another_proxy(self, pool, proxies, retries):
        p = pool(proxies)
        await p.suggest()
        assert p.options == [{"timeout": TIMEOUT, "retries": retries}]

    @pytest.mark.parametrize("error", [
        NetworkError("lost"), QuotaExceeded("blocked"), HttpStatusError(302), HttpStatusError(403),
        HttpStatusError(407), HttpStatusError(500),
    ])
    async def test_tries_another_proxy(self, pool, error):
        p = pool(PROXIES)
        p.scrapers["http://a:1"].asuggest.side_effect = error
        p.scrapers["http://b:1"].asuggest.return_value = ["x"]
        assert await p.suggest() == ["x"]
        assert p.manager.available_proxies == ["http://b:1", "http://c:1"]

    @pytest.mark.parametrize("error", [
        AppNotFound("no app"), ParsingError("format"), HttpStatusError(400), ValueError("argument"),
    ])
    async def test_does_not_retry_when_the_proxy_is_not_the_cause(self, pool, error):
        p = pool(PROXIES)
        p.scrapers["http://a:1"].asuggest.side_effect = error
        with pytest.raises(type(error)):
            await p.suggest()
        assert p.created == ["http://a:1"]
        assert p.manager.available_proxies == PROXIES

    async def test_tries_each_proxy_once_and_raises_the_last_error(self, pool):
        p = pool(PROXIES)
        for proxy, scraper in p.scrapers.items():
            scraper.asuggest.side_effect = NetworkError(proxy)
        with pytest.raises(NetworkError, match="http://c:1"):
            await p.suggest()
        assert [s.asuggest.await_count for s in p.scrapers.values()] == [1, 1, 1]

    async def test_a_failed_proxy_is_avoided_until_all_have_failed(self, pool):
        p = pool(PROXIES[:2])
        a, b = p.scrapers.values()
        a.asuggest.side_effect = NetworkError("lost")
        b.asuggest.return_value = ["x"]
        await p.suggest()
        await p.suggest()
        assert a.asuggest.await_count == 1

        b.asuggest.side_effect = NetworkError("lost")
        a.asuggest.side_effect = None
        a.asuggest.return_value = ["y"]
        assert await p.suggest() == ["y"]
        assert p.manager.available_proxies == PROXIES[:2]

    async def test_a_repeated_proxy_is_not_another_one(self, pool):
        p = pool(PROXIES[:1] * 2)
        p.scrapers["http://a:1"].asuggest.side_effect = NetworkError("lost")
        with pytest.raises(NetworkError):
            await p.suggest()
        assert p.scrapers["http://a:1"].asuggest.await_count == 1
        assert p.options == [{"timeout": TIMEOUT, "retries": RETRIES}]


class TestCallAll:
    async def test_keeps_the_order_and_the_errors(self, pool):
        p = pool()
        missing = AppNotFound("b")
        p.scrapers[None].asuggest.side_effect = [["a"], missing, ["c"]]
        result = await p.client.call_all([lambda client: client.asuggest(term="x")] * 3)
        assert result == [["a"], missing, ["c"]]

    async def test_limits_the_parallel_calls(self, pool):
        p = pool()
        running = peak = 0

        async def call(client):
            nonlocal running, peak
            running += 1
            peak = max(peak, running)
            await asyncio.sleep(0)
            running -= 1

        await asyncio.gather(p.client.call_all([call] * 20), p.client.call_all([call] * 20))
        assert peak == MAX_PARALLEL_CALLS

    @pytest.mark.parametrize("error", [QuotaExceeded("blocked"), NetworkError("lost")])
    async def test_stops_when_google_blocks_or_does_not_answer(self, pool, error):
        p = pool()
        p.scrapers[None].asuggest.side_effect = error
        result = await p.client.call_all([lambda client: client.asuggest(term="x")] * 30)
        assert len(result) == 30
        assert all(item is error for item in result)
        assert p.scrapers[None].asuggest.await_count <= MAX_PARALLEL_CALLS

    async def test_keeps_finished_results_and_passes_on_the_first_error(self, pool):
        p = pool()
        first, second = NetworkError("first"), NetworkError("second")
        # The calls that run at the same time. No other one may start after the errors
        answers = [["a"], ["b"], ["c"], first, second]
        remaining = iter(answers)

        async def call(client):
            answer = next(remaining)
            await asyncio.sleep(0)
            if isinstance(answer, NetworkError):
                raise answer
            return answer

        assert len(answers) == MAX_PARALLEL_CALLS
        assert await p.client.call_all([call] * 8) == answers + [first] * 3

    async def test_raises_an_invalid_argument(self, pool):
        p = pool()
        p.scrapers[None].asuggest.side_effect = ValueError("term cannot be empty")
        with pytest.raises(ValueError, match="term cannot be empty"):
            await p.client.call_all([lambda client: client.asuggest(term="")])


class TestApps:
    async def test_requests_only_the_failed_apps_again(self, pool):
        p = pool(PROXIES)
        a, b, c = p.scrapers.values()
        a.aapps.return_value = [app("1"), NetworkError("lost"), AppNotFound("3"), NetworkError("lost")]
        b.aapps.return_value = [app("2"), app("4")]
        result = await p.client.apps(["1", "2", "3", "4"], country="us", language="en")

        b.aapps.assert_awaited_once_with(["2", "4"], lang="en", country="us")
        c.aapps.assert_not_awaited()
        assert [getattr(item, "app_id", type(item)) for item in result] == ["1", "2", AppNotFound, "4"]
        assert p.manager.available_proxies == ["http://b:1", "http://c:1"]

    async def test_returns_the_errors_when_no_proxy_works(self, pool):
        p = pool(PROXIES)
        for scraper in p.scrapers.values():
            scraper.aapps.return_value = [QuotaExceeded("blocked")]
        (result,) = await p.client.apps(["1"], country="us", language="en")
        assert isinstance(result, QuotaExceeded)

    async def test_requests_a_repeated_id_once(self, pool):
        p = pool()
        p.scrapers[None].aapps.return_value = [app("1"), app("2")]
        result = await p.client.apps(["1", "2", "1"], country="us", language="en")
        assert [item.app_id for item in result] == ["1", "2", "1"]
        p.scrapers[None].aapps.assert_awaited_once_with(["1", "2"], lang="en", country="us")
