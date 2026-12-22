"""Synchronous test facade for HTTPX's in-process ASGI transport."""

import asyncio

import httpx


class LocalClient:
    def __init__(self, app):
        self.app = app

    def _request(self, method, path, **kwargs):
        async def send():
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=self.app), base_url="http://offline.test"
            ) as c:
                return await c.request(method, path, **kwargs)

        return asyncio.run(send())

    def get(self, path, **kwargs):
        return self._request("GET", path, **kwargs)

    def post(self, path, **kwargs):
        return self._request("POST", path, **kwargs)

    def delete(self, path, **kwargs):
        return self._request("DELETE", path, **kwargs)
