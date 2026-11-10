"""Catalogos de Incubus: contrato para el frontend, sesion, cache y copia vencida."""

import httpx
import pytest

from app.core import permissions as p
from app.core.catalog_cache import CACHE_TTL_SECONDS
from app.core.exceptions import UpstreamError
from app.core.incubus_catalogs import IncubusCatalogs
from app.core.service_client import ServiceClient

STATUSES = "/api/v1/catalogs/order-statuses"
FLAGS = "/api/v1/catalogs/result-flags"


def build_catalogs(fake, clock=lambda: 0.0) -> IncubusCatalogs:
    catalogs = IncubusCatalogs.from_client(
        ServiceClient(
            "http://incubus.test",
            audience="incubus",
            transport=httpx.MockTransport(fake.handler),
        )
    )
    catalogs.order_statuses._clock = clock
    return catalogs


async def test_order_statuses_sorted_with_terminal_flag(client, leo):
    leo.login()
    response = await client.get(STATUSES)
    assert response.status_code == 200
    assert [row["code"] for row in response.json()] == ["en_proceso", "finalizada"]
    assert response.json()[1] == {
        "code": "finalizada",
        "name": "Finalizada",
        "sort_order": 20,
        "is_active": True,
        "is_terminal": True,
    }


async def test_result_flags_expose_variant_and_report_visibility(client, leo):
    leo.login()
    response = await client.get(FLAGS)
    assert response.status_code == 200
    assert [row["code"] for row in response.json()] == ["N", "H"]
    assert response.json()[1]["variant"] == "danger"
    assert response.json()[1]["show_in_report"] is True


@pytest.mark.parametrize("url", [STATUSES, FLAGS])
async def test_catalogs_without_session_are_rejected(client, leo, url):
    leo.user = None
    response = await client.get(url)
    assert response.status_code in (401, 403)


@pytest.mark.parametrize("url", [STATUSES, FLAGS])
async def test_catalogs_require_results_view_action(client, leo, url):
    leo.login(tags=[p.FAMILY_VIEW])
    assert (await client.get(url)).status_code == 403


async def test_incubus_down_without_copy_returns_502(client, leo, incubus):
    leo.login()
    incubus.down = True
    assert (await client.get(STATUSES)).status_code == 502


async def test_invalid_variant_from_incubus_returns_502(client, leo, incubus):
    leo.login()
    incubus.catalogs["result-flags"][0]["variant"] = "pink"
    assert (await client.get(FLAGS)).status_code == 502


async def test_cache_until_ttl_then_stale_copy_when_incubus_goes_down(incubus):
    now = [0.0]
    statuses = build_catalogs(incubus, lambda: now[0]).order_statuses
    await statuses.list_all()
    await statuses.list_all()
    assert len(incubus.calls) == 1
    incubus.down = True
    now[0] = CACHE_TTL_SECONDS + 1
    assert [item.code for item in await statuses.list_all()] == [
        "en_proceso",
        "finalizada",
    ]
    assert len(incubus.calls) == 2


async def test_down_without_copy_raises_upstream_error(incubus):
    incubus.down = True
    with pytest.raises(UpstreamError):
        await build_catalogs(incubus).order_statuses.list_all()
