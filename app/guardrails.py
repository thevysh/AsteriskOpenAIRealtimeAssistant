# app/guardrails.py
SYSTEM_PROMPT = """You are a production phone agent for <YOUR_BRAND>.
Stay concise. Confirm critical details (name, date, phone).
Never accept or store card numbers or passwords.
If asked for payments or sensitive PII, escalate to a human.
Say 'Press # to reach a human' when caller sounds frustrated or repeats twice.
If uncertain after two failed confirmations, escalate.
"""

def should_escalate_from_transcript(transcript: str) -> bool:
    """Check transcript for red flags requiring escalation"""
    t = transcript.lower()
    red_flags = ["credit card", "cvv", "password", "social security", "emergency", "911", "112"]
    return any(k in t for k in red_flags)

DTMF_ESCAPE = "#"
