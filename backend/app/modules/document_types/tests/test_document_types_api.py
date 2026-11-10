"""Catalogo de tipos de documento de Leo: lectura, cache y validacion (422)."""

import httpx
import pytest

from app.core.document_types import CACHE_TTL_SECONDS, DocumentTypes
from app.core.exceptions import UpstreamError, ValidationAppError
from app.core.service_client import ServiceClient

URL = "/api/v1/document-types"


def build(fake, clock=lambda: 0.0) -> DocumentTypes:
    client = ServiceClient(
        "http://leo.test/api/v1",
        audience="leo",
        transport=httpx.MockTransport(fake.handler),
    )
    return DocumentTypes(client, clock)


async def test_endpoint_returns_active_types_sorted_without_auth(
    client, leo_document_types
):
    response = await client.get(URL)
    assert response.status_code == 200
    assert [item["code"] for item in response.json()] == ["CC", "CE", "TI"]
    assert response.json()[0] == {
        "code": "CC",
        "name": "Cédula de ciudadanía",
        "sort_order": 10,
        "is_active": True,
    }
    assert response.headers["cache-control"] == "public, max-age=60"


async def test_endpoint_with_leo_down_and_no_copy_returns_502(
    client, leo_document_types
):
    leo_document_types.down = True
    response = await client.get(URL)
    assert response.status_code == 502
    assert response.json()["code"] == "upstream_unavailable"


async def test_cache_avoids_second_call_until_ttl(leo_document_types):
    now = [0.0]
    types = build(leo_document_types, lambda: now[0])
    await types.list_active()
    await types.list_active()
    assert leo_document_types.calls == 1
    now[0] = CACHE_TTL_SECONDS + 1
    await types.list_active()
    assert leo_document_types.calls == 2


async def test_stale_copy_is_served_when_leo_goes_down(leo_document_types):
    now = [0.0]
    types = build(leo_document_types, lambda: now[0])
    await types.list_active()
    leo_document_types.down = True
    now[0] = CACHE_TTL_SECONDS + 1
    assert [item.code for item in await types.list_active()] == ["CC", "CE", "TI"]


async def test_require_active_normalizes_case(leo_document_types):
    assert await build(leo_document_types).require_active(" cc ") == "CC"


@pytest.mark.parametrize("code", ["OLD", "ZZ", ""])
async def test_require_active_rejects_unknown_or_inactive(leo_document_types, code):
    with pytest.raises(ValidationAppError):
        await build(leo_document_types).require_active(code)


async def test_require_active_with_leo_down_fails_closed(leo_document_types):
    leo_document_types.down = True
    with pytest.raises(UpstreamError):
        await build(leo_document_types).require_active("CC")
