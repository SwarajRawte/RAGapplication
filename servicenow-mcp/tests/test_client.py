import asyncio
import base64

import httpx
import pytest

from app.client import ServiceNowClient
from app.config import ConfigurationError, ServiceNowSettings


def run(coroutine):
    return asyncio.run(coroutine)


def test_bearer_search_uses_safe_bounded_query():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["request"] = request
        return httpx.Response(200, json={"result": [{"number": "INC0010001"}]})

    settings = ServiceNowSettings("https://dev.service-now.com", auth_mode="bearer", token="secret")

    async def scenario():
        async with ServiceNowClient(settings, httpx.MockTransport(handler)) as client:
            result = await client.search_incidents("cache^priority=1", priority="2", limit=500)
            assert result[0]["number"] == "INC0010001"

    run(scenario())
    request = seen["request"]
    assert request.headers["Authorization"] == "Bearer secret"
    assert "cache priority 1" in request.url.params["sysparm_query"]
    assert request.url.params["sysparm_limit"] == "100"


def test_basic_auth_header_is_applied():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["authorization"] = request.headers["Authorization"]
        return httpx.Response(200, json={"result": []})

    settings = ServiceNowSettings("https://dev.service-now.com", username="user", password="pass")

    async def scenario():
        async with ServiceNowClient(settings, httpx.MockTransport(handler)) as client:
            await client.search_incidents()

    run(scenario())
    expected = base64.b64encode(b"user:pass").decode()
    assert seen["authorization"] == f"Basic {expected}"


def test_cookie_write_requires_and_sends_xsrf_token():
    no_xsrf = ServiceNowSettings("https://dev.service-now.com", auth_mode="cookie", cookie="JSESSIONID=abc")

    async def rejected():
        async with ServiceNowClient(no_xsrf, httpx.MockTransport(lambda _: httpx.Response(500))) as client:
            await client.create_incident("Database connection failure")

    with pytest.raises(ConfigurationError, match="SN_XSRF_TOKEN"):
        run(rejected())

    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["cookie"] = request.headers["Cookie"]
        seen["xsrf"] = request.headers["X-UserToken"]
        return httpx.Response(201, json={"result": {"number": "INC0010002"}})

    settings = ServiceNowSettings(
        "https://dev.service-now.com", auth_mode="cookie", cookie="JSESSIONID=abc", xsrf_token="token-value"
    )

    async def accepted():
        async with ServiceNowClient(settings, httpx.MockTransport(handler)) as client:
            return await client.create_incident("Database connection failure")

    assert run(accepted())["number"] == "INC0010002"
    assert seen == {"cookie": "JSESSIONID=abc", "xsrf": "token-value"}


def test_update_rejects_unapproved_fields_without_request():
    settings = ServiceNowSettings("https://dev.service-now.com", auth_mode="bearer", token="secret")

    async def scenario():
        async with ServiceNowClient(settings, httpx.MockTransport(lambda _: httpx.Response(500))) as client:
            await client.update_incident("INC0010001", {"sys_created_by": "admin"})

    with pytest.raises(ValueError, match="Unsupported update field"):
        run(scenario())
