# app/rtp.py
import struct
from dataclasses import dataclass

RTP_VERSION = 2
PT_DYN = 118  # typical dynamic payload id used by Asterisk for slin16

@dataclass
class RtpState:
    seq: int = 1
    ts: int = 0
    ssrc: int = 0x12345678

def build_rtp(payload: bytes, st: RtpState) -> bytes:
    """Build RTP packet with 12-byte header + payload"""
    # 12-byte RTP header: V/P/X/CC, M/PT, seq, ts, ssrc
    vpxcc = (RTP_VERSION << 6)
    mpt = PT_DYN  # no marker bit for continuous audio
    header = struct.pack("!BBHII", vpxcc, mpt, st.seq & 0xFFFF, st.ts & 0xFFFFFFFF, st.ssrc)
    st.seq = (st.seq + 1) & 0xFFFF
    st.ts = (st.ts + 320) & 0xFFFFFFFF  # 16kHz * 0.02s
    return header + payload

def parse_rtp(packet: bytes) -> bytes:
    """Extract payload from RTP packet"""
    if len(packet) < 12:  # invalid
        return b""
    # Ignore header fields; return payload only
    return packet[12:]
