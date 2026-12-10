"""Bug-hunt reproductions. The first test fails on main; the second guards the fix."""

from __future__ import annotations

from urllib.parse import parse_qs, urlsplit

from tests.fixtures import page
from tests.http_server import Reply, Server
from tests.test_http import MODES, collect, session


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
