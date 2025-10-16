# app/ari.py
import aiohttp
import asyncio
import json
from typing import Callable, Awaitable

class Ari:
    def __init__(self, base_url: str, user: str, password: str, app: str):
        self.base = base_url.rstrip("/")
        self.auth = aiohttp.BasicAuth(user, password)
        self.app = app

    async def events(self, handler: Callable[[dict], Awaitable[None]]):
        """Listen to ARI events stream"""
        url = f"{self.base}/events?app={self.app}"
        async with aiohttp.ClientSession(auth=self.auth) as sess:
            async with sess.get(url) as resp:
                async for line in resp.content:
                    if not line or line == b"\n":
                        continue
                    try:
                        evt = json.loads(line.decode(errors="ignore"))
                        await handler(evt)
                    except Exception:
                        continue

    async def post(self, path: str, **params):
        """POST request to ARI endpoint"""
        async with aiohttp.ClientSession(auth=self.auth) as sess:
            async with sess.post(f"{self.base}{path}", params=params) as resp:
                if resp.status >= 300:
                    raise RuntimeError(await resp.text())
                return await resp.json(content_type=None)

    async def get_var(self, channel_id: str, variable: str) -> str:
        """Get channel variable value"""
        async with aiohttp.ClientSession(auth=self.auth) as sess:
            async with sess.get(
                f"{self.base}/channels/{channel_id}/variable",
                params={"variable": variable}
            ) as resp:
                j = await resp.json()
                return j.get("value", "")

    async def bridge_create(self, bridge_id: str):
        """Create a mixing bridge"""
        return await self.post("/bridges", type="mixing", bridgeId=bridge_id)

    async def bridge_add(self, bridge_id: str, channel_id: str):
        """Add channel to bridge"""
        async with aiohttp.ClientSession(auth=self.auth) as sess:
            async with sess.post(
                f"{self.base}/bridges/{bridge_id}/addChannel",
                params={"channel": channel_id}
            ) as resp:
                if resp.status >= 300:
                    raise RuntimeError(await resp.text())

    async def external_media(self, channel_id: str, host: str, fmt="slin16", direction="both"):
        """Create ExternalMedia channel"""
        return await self.post(
            "/channels/externalMedia",
            app=self.app,
            channelId=channel_id,
            external_host=host,
            format=fmt,
            direction=direction
        )

    async def continue_in_dialplan(self, channel_id: str, context: str, exten: str, priority: int = 1):
        """Continue channel in dialplan (for handoff to human)"""
        async with aiohttp.ClientSession(auth=self.auth) as sess:
            async with sess.post(
                f"{self.base}/channels/{channel_id}/continue",
                params={"context": context, "extension": exten, "priority": priority}
            ) as resp:
                if resp.status >= 300:
                    raise RuntimeError(await resp.text())
