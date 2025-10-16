# Production Voice Agent with OpenAI Realtime API + Asterisk SIP

A production-ready voice agent that connects Asterisk SIP to OpenAI's Realtime API for natural voice conversations over phone calls.

## Architecture

```
PSTN/SIP trunk
      ↓ Asterisk (PJSIP)
  ├─ inbound context → Stasis(app)
  ├─ mixing bridge (caller + external media)
  └─ ExternalMedia channel ⇄ RTP (slin16/16k)
                          ↑                   ↓
                    UDP sockets         OpenAI Realtime
                  (recv/send RTP)      (WebSocket: PCM16)
                       Python service with:
                       • server-VAD turn detection
                       • barge-in cancellation
                       • DTMF → human handoff
                       • moderation + prompts
                       • Prometheus /metrics
```

## Features

- **Real-time bidirectional audio**: Stream audio between Asterisk and OpenAI Realtime API
- **Server-VAD**: Automatic turn detection with configurable silence duration
- **Barge-in support**: Interrupt AI responses naturally
- **Guardrails**: Built-in moderation and escalation policies
- **DTMF fallback**: Press # to reach a human operator
- **Production observability**: Prometheus metrics, health checks
- **NAT-aware**: Properly configured for real-world network scenarios

## Project Structure

```
voice-agent-py/
├─ asterisk/              # Asterisk configuration files
│  ├─ pjsip.conf         # SIP trunk configuration
│  ├─ extensions.conf    # Dialplan: inbound routing to Stasis
│  ├─ http.conf          # ARI HTTP server config
│  └─ ari.conf           # ARI authentication
├─ app/                   # Python application
│  ├─ main.py            # Entry point: ARI event loop
│  ├─ ari.py             # ARI client (REST + events)
│  ├─ realtime.py        # OpenAI Realtime WebSocket session
│  ├─ rtp.py             # RTP packetizer/depacketizer
│  ├─ guardrails.py      # Prompts, moderation, policies
│  ├─ tools.py           # Function calling (optional)
│  ├─ observability.py   # Prometheus metrics + HTTP server
│  └─ settings.py        # Environment configuration
├─ requirements.txt       # Python dependencies
├─ docker-compose.yml    # Optional: containerized deployment
└─ .env.example          # Environment variables template
```

## Requirements

- **Ubuntu 22.04/24.04** (or compatible Linux distribution)
- **Asterisk 20/22+** with PJSIP and ARI enabled
- **Python 3.10+**
- **SIP trunk** from any carrier (Twilio, Bandwidth, etc.)
- **OpenAI API key** with Realtime API access
- **Public IP** or properly configured NAT

## Installation

### 1. Install Asterisk

```bash
# Ubuntu/Debian
sudo apt update
sudo apt install asterisk

# Or compile from source for latest version
# See: https://wiki.asterisk.org/wiki/display/AST/Building+and+Installing+Asterisk
```

### 2. Configure Asterisk

Copy the configuration files to your Asterisk config directory:

```bash
sudo cp asterisk/*.conf /etc/asterisk/
```

**Important**: Edit the following files with your actual values:

- `asterisk/pjsip.conf`: Update SIP trunk credentials
- `asterisk/ari.conf`: Change the ARI password

Then reload Asterisk:

```bash
sudo asterisk -rx "core reload"
```

### 3. Configure RTP and Firewall

Edit `/etc/asterisk/rtp.conf`:

```ini
[general]
rtpstart=10000
rtpend=20000
strictrtp=yes
```

Open firewall ports:

```bash
# SIP signaling
sudo ufw allow 5060/udp

# RTP media
sudo ufw allow 10000:20000/udp

# ARI HTTP
sudo ufw allow 8088/tcp

# Metrics/health
sudo ufw allow 3000/tcp
```

### 4. Install Python Application

```bash
# Create virtual environment
python3 -m venv .venv
source .venv/bin/activate  # On Windows: .venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt
```

### 5. Configure Environment

```bash
# Copy example environment file
cp .env.example .env

# Edit .env with your credentials
nano .env
```

Required environment variables:

```bash
ASTERISK_ARI_URL=http://127.0.0.1:8088/ari
ASTERISK_ARI_USER=voiceapp
ASTERISK_ARI_PASS=your_ari_password_here
STASIS_APP=voice-agent

OPENAI_API_KEY=sk-your-openai-api-key-here
OPENAI_MODEL=gpt-realtime
OPENAI_VOICE=verse  # Options: alloy, echo, shimmer, ash, ballad, coral, sage, verse

SERVICE_HOST=0.0.0.0
SERVICE_PORT=3000
```

## Running

### Development

```bash
# Activate virtual environment
source .venv/bin/activate  # On Windows: .venv\Scripts\activate

# Run the application
python -m app.main
```

The service will:
- Listen for ARI events from Asterisk
- Expose metrics at `http://localhost:3000/metrics`
- Expose health check at `http://localhost:3000/healthz`

### Production (with Docker)

```bash
# Build and start services
docker-compose up -d

# View logs
docker-compose logs -f voice-agent

# Stop services
docker-compose down
```

## Configuration

### Customize System Prompt

Edit `app/guardrails.py` to customize the AI agent's behavior:

```python
SYSTEM_PROMPT = """You are a production phone agent for <YOUR_BRAND>.
Stay concise. Confirm critical details (name, date, phone).
Never accept or store card numbers or passwords.
If asked for payments or sensitive PII, escalate to a human.
Say 'Press # to reach a human' when caller sounds frustrated or repeats twice.
If uncertain after two failed confirmations, escalate.
"""
```

### Add Custom Function Tools

Edit `app/tools.py` to add function calling capabilities:

```python
TOOLS_SCHEMA = [
    {
        "type": "function",
        "name": "create_ticket",
        "description": "Create a support ticket",
        "parameters": {
            "type": "object",
            "properties": {
                "name": {"type": "string"},
                "phone": {"type": "string"},
                "summary": {"type": "string"}
            },
            "required": ["name", "summary"]
        }
    }
]
```

### NAT Configuration

If your server is behind NAT, update `asterisk/pjsip.conf`:

```ini
[transport-udp]
type=transport
protocol=udp
bind=0.0.0.0:5060
local_net=10.0.0.0/24
external_media_address=YOUR.PUBLIC.IP.ADDRESS
external_signaling_address=YOUR.PUBLIC.IP.ADDRESS
```

## Monitoring

### Prometheus Metrics

Available metrics at `http://localhost:3000/metrics`:

- `calls_total` - Total number of answered calls
- `active_calls` - Current active calls
- `rtp_in_bytes` - RTP bytes received from Asterisk
- `rtp_out_bytes` - RTP bytes sent to Asterisk
- `realtime_ws_send_ms` - WebSocket send latency histogram

### Grafana Dashboard

If using docker-compose:

1. Access Grafana at `http://localhost:3001`
2. Login with `admin/admin`
3. Add Prometheus data source: `http://prometheus:9090`
4. Create dashboards for call metrics

## Troubleshooting

### No audio in calls

1. Check `UNICASTRTP_LOCAL_*` variables are being fetched:
   ```bash
   asterisk -rx "core show channels verbose"
   ```

2. Verify RTP ports are open:
   ```bash
   sudo netstat -ulnp | grep -E "10000|42000"
   ```

3. Enable Asterisk RTP debugging:
   ```bash
   asterisk -rx "rtp set debug on"
   ```

### WebSocket connection fails

1. Verify OpenAI API key has Realtime access
2. Check network connectivity to `api.openai.com`
3. Review application logs for error messages

### Asterisk ARI connection fails

1. Verify ARI is enabled:
   ```bash
   asterisk -rx "ari show status"
   ```

2. Check HTTP server is running:
   ```bash
   curl http://localhost:8088/ari/api-docs/resources.json -u voiceapp:password
   ```

### First word is cut off

This is a common VAD warm-up issue. The code already includes a silence buffer:

```python
# In app/realtime.py
silence = bytes(16000//2)  # ~0.5s silence
await ws.send(json.dumps({
    "type": "input_audio_buffer.append",
    "audio": base64.b64encode(silence).decode()
}))
```

Adjust the duration if needed.

## Security Best Practices

1. **Never expose OpenAI API keys** in client-side code
2. **Use strong passwords** for ARI authentication
3. **Enable firewall** and restrict ports to necessary traffic only
4. **Implement call rate limiting** to prevent abuse
5. **Log and monitor** all calls for compliance
6. **Mask sensitive data** in logs and metrics
7. **Regularly update** Asterisk and dependencies

## Production Checklist

- [ ] NAT configuration if behind firewall
- [ ] Codec alignment (slin16 on ExternalMedia)
- [ ] Firewall rules for SIP + RTP ports
- [ ] Strong ARI credentials
- [ ] Valid OpenAI API key with Realtime access
- [ ] SIP trunk configured and registered
- [ ] Monitoring and alerting configured
- [ ] Call recording compliance (if applicable)
- [ ] DTMF fallback to human operator
- [ ] Emergency number handling (911/112)
- [ ] Load testing with realistic call volumes

## Testing

### Test with SIPp

```bash
# Install SIPp
sudo apt install sip-tester

# Run load test
sipp -sn uac -d 10000 -s YOUR_DID YOUR_ASTERISK_IP:5060
```

### Manual Testing

1. Call your DID from a phone
2. Speak naturally to the AI agent
3. Try interrupting (barge-in)
4. Press # to test DTMF handoff
5. Check metrics endpoint

## License

This project is provided as-is for educational and production use.

## Support

For issues and questions:
- Review the troubleshooting section above
- Check Asterisk logs: `sudo asterisk -rx "core show logs"`
- Review application logs
- Consult OpenAI Realtime API documentation

## References

- [Asterisk ARI Documentation](https://docs.asterisk.org/Asterisk_18_Documentation/API_Documentation/Asterisk_REST_Interface/)
- [OpenAI Realtime API](https://platform.openai.com/docs/guides/realtime)
- [ExternalMedia Channel](https://docs.asterisk.org/Asterisk_18_Documentation/API_Documentation/Asterisk_REST_Interface/External_Media_REST_API/)
- [Prometheus Python Client](https://github.com/prometheus/client_python)
