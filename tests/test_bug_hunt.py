"""Bug-hunt reproductions. Tests named for a bug fail on main; the guard passes."""

from __future__ import annotations

from urllib.parse import parse_qs, urlsplit

import pytest

from tests.fixtures import ORG, REVIEW, page, review
from tests.http_server import Reply, Request, Server
from tests.test_http import MODES, Clock, call, collect, session


def query(path: str) -> dict[str, list[str]]:
    return parse_qs(urlsplit(path).query)


@MODES
async def test_iter_reviews_does_not_ask_for_filter_choices_it_discards(mode: str) -> None:
    # The contract: include_filters=false "leaves the filter choices unread ...
    # for a caller that already holds them, such as one reading a further page."
    # iter_reviews yields only items, so it never needs page.filters.
    pages = [
        page(cursor="c1", truncated=True),
        page(cursor="c2", truncated=True),
        page(),
    ]
    with Server(lambda request, index: Reply(body=pages[index])) as server:
        async with session(mode, server.url) as client:
            reviews = await collect(client)
        assert len(reviews) == len(pages)
        sent = [query(request.path) for request in server.requests]
    assert [q.get("include_filters") for q in sent] == [["false"]] * len(pages)


@MODES
async def test_iter_reviews_keeps_an_explicit_include_filters(mode: str) -> None:
    # Guard for the fix: an explicit caller choice must still be sent as given.
    with Server(lambda request, index: Reply(body=page())) as server:
        async with session(mode, server.url) as client:
            await collect(client, filters={"include_filters": True})
        assert query(server.requests[0].path).get("include_filters") == ["true"]


class ServerRestart(Exception):
    """Ends the request without a response, as a restarting server or reset proxy does."""


@MODES
async def test_wait_for_review_survives_one_dropped_connection(
    mode: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    clock = Clock(monkeypatch)

    def respond(request: Request, index: int) -> Reply:
        if index == 0:
            raise ServerRestart
        return Reply(body=review())

    with Server(respond) as server:
        async with session(mode, server.url) as client:
            result = await call(client, "wait_for_review", ORG, REVIEW, timeout=60)
        # A one-off network failure with 60 s of budget left should not end the wait.
        assert result.status == "COMPLETED"
        assert len(server.requests) == 2
    assert clock.delays and sum(clock.delays) < 60
