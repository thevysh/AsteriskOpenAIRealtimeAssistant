# app/main.py
import asyncio
import os
from aiohttp import web
from uuid import uuid4

from .settings import *
from .ari import Ari
from .realtime import RealtimeBridge
from .observability import web_app, calls_total, active_calls

UDP_BASE = 42000

async def handle_event(ari: Ari, evt: dict):
    """Handle ARI events, primarily StasisStart for incoming calls"""
    t = evt.get("type")
    if t != "StasisStart":
        return
    ch = evt["channel"]["id"]
    calls_total.inc()
    active_calls.inc()

    # Create a mixing bridge; add caller
    bridge_id = f"b-{ch}"
    await ari.bridge_create(bridge_id)
    await ari.bridge_add(bridge_id, ch)

    # Bind a UDP port for Asterisk to send us RTP
    udp_port = UDP_BASE + (int(ch[-4:], 16) % 500) if len(ch) >= 4 else UDP_BASE

    # Create ExternalMedia into same Stasis app; add to bridge
    em_id = f"ext-{uuid4()}"
    em = await ari.external_media(em_id, host=f"127.0.0.1:{udp_port}", fmt="slin16", direction="both")
    await ari.bridge_add(bridge_id, em["id"])

    # Ask Asterisk where to send audio back (the *local* RTP sink on the EM chan)
    rtp_port = await ari.get_var(em["id"], "UNICASTRTP_LOCAL_PORT")
    rtp_addr = await ari.get_var(em["id"], "UNICASTRTP_LOCAL_ADDRESS")
    if not (rtp_addr and rtp_port):
        raise RuntimeError("Asterisk didn't expose UNICASTRTP_LOCAL_* for ExternalMedia")

    # Start the realtime bridge
    rb = RealtimeBridge(
        openai_key=OPENAI_API_KEY,
        model=OPENAI_MODEL,
        voice=OPENAI_VOICE,
        asterisk_rtp_host=rtp_addr,
        asterisk_rtp_port=int(rtp_port),
        udp_bind_port=udp_port
    )
    try:
        await rb.start()
    finally:
        active_calls.dec()

async def main():
    """Main entry point: start web server for metrics and ARI event loop"""
    # web server for /metrics /healthz
    app = web_app()
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, SERVICE_HOST, SERVICE_PORT)
    await site.start()

    ari = Ari(ASTERISK_ARI_URL, ASTERISK_ARI_USER, ASTERISK_ARI_PASS, STASIS_APP)
    await ari.events(lambda e: asyncio.create_task(handle_event(ari, e)))

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
