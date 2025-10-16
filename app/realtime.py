# app/realtime.py
import asyncio
import base64
import json
import websockets
import socket
from .rtp import build_rtp, parse_rtp, RtpState
from .observability import rtp_in_bytes, rtp_out_bytes, ws_send_latency
from .guardrails import SYSTEM_PROMPT, should_escalate_from_transcript
from .tools import TOOLS_SCHEMA, handle_tool_call

class RealtimeBridge:
    def __init__(self, openai_key: str, model: str, voice: str,
                 asterisk_rtp_host: str, asterisk_rtp_port: int, udp_bind_port: int):
        self.key = openai_key
        self.model = model
        self.voice = voice
        self.ast_host = asterisk_rtp_host
        self.ast_port = int(asterisk_rtp_port)
        self.udp_port = int(udp_bind_port)
        self._udp = None
        self._ws = None
        self._rtp = RtpState()
        self._stop = asyncio.Event()

    async def start(self):
        """Start the bidirectional audio bridge"""
        # UDP to receive RTP from Asterisk
        loop = asyncio.get_running_loop()
        self._udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self._udp.bind(("0.0.0.0", self.udp_port))
        self._udp.setblocking(False)

        async with websockets.connect(
            f"wss://api.openai.com/v1/realtime?model={self.model}",
            extra_headers={"Authorization": f"Bearer {self.key}"}
        ) as ws:
            self._ws = ws
            # Configure session: server-VAD + voice + PCM16
            await ws.send(json.dumps({
                "type": "session.update",
                "session": {
                    "instructions": SYSTEM_PROMPT,
                    "voice": self.voice,
                    "turn_detection": {"type": "server_vad", "silence_duration_ms": 300},
                    "input_audio_format": {"type": "pcm16", "sample_rate_hz": 16000},
                    "output_audio_format": {"type": "pcm16", "sample_rate_hz": 16000},
                    "input_audio_transcription": {"enabled": True},
                    "tools": TOOLS_SCHEMA
                }
            }))

            # Push a touch of silence so VAD doesn't stumble on first packets
            silence = bytes(16000//2)  # ~0.5s @16k x 2 bytes
            await ws.send(json.dumps({
                "type": "input_audio_buffer.append",
                "audio": base64.b64encode(silence).decode()
            }))

            recv_task = asyncio.create_task(self._recv_ws())
            send_task = asyncio.create_task(self._pump_udp_to_ws())
            await asyncio.wait([recv_task, send_task], return_when=asyncio.FIRST_COMPLETED)

    async def _pump_udp_to_ws(self):
        """UDP → Realtime input_audio_buffer.append"""
        while not self._stop.is_set():
            try:
                data = await asyncio.get_running_loop().sock_recv(self._udp, 4096)
            except (asyncio.CancelledError, OSError):
                break
            pcm = parse_rtp(data)
            if not pcm:
                continue
            rtp_in_bytes.inc(len(pcm))
            msg = json.dumps({
                "type": "input_audio_buffer.append",
                "audio": base64.b64encode(pcm).decode()
            })
            t0 = asyncio.get_event_loop().time()
            await self._ws.send(msg)
            ws_send_latency.observe((asyncio.get_event_loop().time() - t0)*1000)

    async def _recv_ws(self):
        """Realtime events → send PCM back to Asterisk as RTP"""
        while not self._stop.is_set():
            raw = await self._ws.recv()
            if not isinstance(raw, (str, bytes)):
                continue
            try:
                evt = json.loads(raw if isinstance(raw, str) else raw.decode())
            except Exception:
                continue

            t = evt.get("type")
            if t == "response.output_audio.delta":
                pcm = base64.b64decode(evt["delta"])
                # Packetize into 20ms frames (640 bytes = 320 samples * 2 bytes)
                for i in range(0, len(pcm), 640):
                    pkt = build_rtp(pcm[i:i+640], self._rtp)
                    self._udp.sendto(pkt, (self.ast_host, self.ast_port))
                    rtp_out_bytes.inc(len(pkt))
            elif t == "response.input_audio_transcription.delta":
                # streaming transcript; check soft-guardrails
                if should_escalate_from_transcript(evt.get("delta", "")):
                    # optional: send a tool call / escalate flag
                    pass
            elif t == "response.tool_call":
                # model requested a tool
                call = evt["call"]
                result = await handle_tool_call(call["name"], call.get("arguments", "{}"))
                await self._ws.send(json.dumps({
                    "type": "tool.output",
                    "call_id": call["id"],
                    "output": json.dumps(result)
                }))
            elif t == "response.completed":
                # turn ended; continue
                pass

    async def stop(self):
        """Stop the bridge and cleanup resources"""
        self._stop.set()
        try:
            if self._ws:
                await self._ws.close()
        finally:
            if self._udp:
                self._udp.close()
