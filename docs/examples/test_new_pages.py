"""What the pages of a cache's setup, memo, invalidation of everything, soft tags and stats show."""

from __future__ import annotations

import importlib

import httpx
import pytest
from tests.harness.helpers import call


@pytest.mark.parametrize("side", ["sync", "async"])
def test_a_cache_takes_every_option_of_its_setup(side: str) -> None:
    example = importlib.import_module(f"examples.setup.cache_options_{side}")

    assert repr(example.cache).endswith("prefix='shop:')")


@pytest.mark.parametrize("side", ["sync", "async"])
async def test_a_memo_block_reads_a_user_once(side: str, monkeypatch: pytest.MonkeyPatch) -> None:
    example = importlib.import_module(f"examples.caching_functions.memo_{side}")
    reads: list[object] = []
    backend_type = type(example.cache._backend.backend)  # noqa: SLF001 - the reads of the backend the page counts on
    read = backend_type.get_many

    def counted(backend: object, keys: list[str]) -> object:
        reads.append(keys)
        return read(backend, keys)

    monkeypatch.setattr(backend_type, "get_many", counted)

    shown = await call(example.show_profile, 1)

    assert shown == "Ada, editable: True"
    assert len(reads) == 1


@pytest.mark.parametrize("side", ["sync", "async"])
async def test_every_report_goes_at_once_and_then_from_the_backend(side: str) -> None:
    example = importlib.import_module(f"examples.invalidation.all_{side}")
    await call(example.get_report, "2026-11-29")

    await call(example.after_a_fix_of_the_report)
    freed = await call(example.free_the_space)

    assert freed == 1


@pytest.mark.parametrize("side", ["sync", "async"])
async def test_a_soft_invalidation_answers_the_old_price_while_it_reloads(side: str) -> None:
    example = importlib.import_module(f"examples.invalidation.soft_{side}")
    await call(example.get_product, 1)

    await call(example.after_the_prices_changed)
    product = await call(example.get_product, 1)

    assert product == {"id": 1, "price_cents": 1999}


@pytest.mark.parametrize("side", ["sync", "async"])
async def test_the_stats_tell_the_hit_ratio(side: str) -> None:
    example = importlib.import_module(f"examples.observability.stats_{side}")

    [line] = await call(example.main)

    assert line.endswith("get_rate: 4 calls, 75% hits")


async def test_a_cdn_keeps_the_freshness_and_the_client_asks_again() -> None:
    example = importlib.import_module("examples.web.cdn_fastapi")
    transport = httpx.ASGITransport(app=example.app)
    async with httpx.AsyncClient(transport=transport, base_url="http://shop.test") as client:
        response = await client.get("/products/1")

    assert response.headers["cache-control"] == "no-cache"
    assert response.headers["cdn-cache-control"].endswith(", stale-while-revalidate=30")
    assert response.headers["cache-tag"] == "product:1,products"


@pytest.mark.parametrize("side", ["sync", "async"])
async def test_a_commit_of_a_dependency_invalidates_the_cached_name(side: str) -> None:
    example = importlib.import_module(f"examples.integrations.sqlalchemy_{side}")
    await call(example.add_user)
    transport = httpx.ASGITransport(app=example.app)

    async with httpx.AsyncClient(transport=transport, base_url="http://shop.test") as client:
        before = (await client.get("/users/1")).json()
        await client.put("/users/1", params={"name": "Grace"})
        after = (await client.get("/users/1")).json()
    await call(example.engine.dispose)

    assert (before, after) == ("Ada", "Grace")
