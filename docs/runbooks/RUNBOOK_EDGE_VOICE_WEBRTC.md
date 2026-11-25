# Operational Runbook: Sovereign Edge Voice Streaming & WebRTC Audio Pipelines

**Runbook ID:** RB-OPS-100  
**Audience:** Voice Systems Engineers, Audio Streaming Operators, SREs  
**Applies to:** Retriever AI Engine (v0.85.0+, Milestone 100)  
**Platform Battery:** Battery #18 (`sovereign_edge_voice`)  

---

## 1. System Overview & Audio Flow

The Sovereign Edge Voice pipeline delivers sub-300ms glass-to-ear voice conversational interactions with zero third-party cloud audio egress:
- **Speech-to-Text (STT):** Local Whisper ASR (`whisper_cpp_sovereign_edge`) executing on edge CPU/GPU.
- **Voice Activity Detection (VAD):** In-process mathematical RMS Energy ($E_{\text{RMS}}$) and Zero-Crossing Rate (ZCR) endpointing.
- **Cognitive Interlock:** Low-latency streaming response from Retriever RAG or direct LLM.
- **Text-to-Speech (TTS):** Local streaming neural TTS synthesis (`neural_natural`, `neural_expressive`, `sovereign_local`) emitting PCM16/Opus audio chunks over WebSocket/WebRTC.

```text
  [ Client Browser / Native App ]                             [ Retriever Voice Gateway ]
                 │                                                          │
                 │ 1. POST /v1/tenants/{id}/voice/session                   │
                 ├─────────────────────────────────────────────────────────►│
                 │◄─────────────────────────────────────────────────────────┤ (Returns Session Config)
                 │                                                          │
                 │ 2. WebSocket / WebRTC Audio Stream (PCM16 / Opus)        │
                 │ ════════════════════════════════════════════════════════ │
                 │ (Raw Audio Frames) ──► RMS/ZCR VAD ──► Local Whisper STT │
                 │                                         │                │
                 │                                         ▼                │
                 │ ◄── Audio Packets ◄── Local Neural TTS ◄── RAG Context   │
```

---

## 2. Health Monitoring & Observability Commands

### 2.1 Verify Voice Battery Status
Confirm that Battery #18 (`sovereign_edge_voice`) is operational:

```bash
curl -s -H "X-Admin-Master-Key: $ADMIN_MASTER_KEY" \
  http://localhost:8000/v1/admin/voice/telemetry | jq .
```

**Expected Output:**
```json
{
  "status": "healthy",
  "battery_id": "sovereign_edge_voice",
  "whisper_model": "whisper_cpp_sovereign_edge",
  "tts_provider": "edge_neural_tts_streamer",
  "active_webrtc_sessions": 3,
  "avg_roundtrip_latency_ms": 240.5,
  "vad_active_ratio": 0.32
}
```

---

## 3. Standard Operational Procedures (SOPs)

### SOP-VOICE-01: Initiating a Voice Session

Clients initialize a session via the voice session endpoint:

```bash
curl -X POST "http://localhost:8000/v1/tenants/$TENANT_ID/voice/session" \
  -H "Authorization: Bearer $TENANT_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "user_id": "user-123",
    "sample_rate_hz": 16000,
    "channels": 1,
    "vad_sensitivity": 0.65,
    "selected_voice": "neural_natural",
    "audio_codec": "pcm16"
  }' | jq .
```

### SOP-VOICE-02: Testing Standalone Whisper Edge Transcription

Verify standalone audio transcription without full WebRTC initialization:

```bash
curl -X POST "http://localhost:8000/v1/tenants/$TENANT_ID/voice/transcribe" \
  -H "Authorization: Bearer $TENANT_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "audio_base64": "<base64-encoded-pcm16-payload>",
    "sample_rate_hz": 16000
  }' | jq .
```

### SOP-VOICE-03: Testing Local Neural Audio Synthesis

Verify text-to-speech audio streaming:

```bash
curl -X POST "http://localhost:8000/v1/tenants/$TENANT_ID/voice/synthesize" \
  -H "Authorization: Bearer $TENANT_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "text": "The Retriever platform is currently running with zero replication lag.",
    "selected_voice": "neural_natural",
    "speed": 1.0
  }' | jq .
```

---

## 4. Incident Triage & Troubleshooting Matrix

| Incident Symptom | Probable Cause | Immediate Remediation |
| :--- | :--- | :--- |
| **ICE Connection Fails (`Failed to gather candidates`)** | NAT firewall blocking UDP ports 10000–20000; STUN server unreachable. | Verify STUN configuration (`stun:stun.l.google.com:19302`) and ensure coturn TURN relay is online. |
| **Audio Buffer Underrun / Stuttering** | Jitter buffer too small for erratic client Wi-Fi connection. | Increase `min_jitter_buffer_ms` from 50ms to 120ms in session negotiation configuration. |
| **Premature Speech Cutoff** | RMS/ZCR VAD silence threshold or sensitivity misaligned. | Tune `vad_sensitivity` in `/v1/tenants/{tenantId}/voice/session` payload. |
| **High End-to-End Latency (>600ms)** | Whisper running on CPU instead of GPU/Metal backend. | Verify `ctranslate2` or `whisper.cpp` accelerator detects CUDA / Metal compute devices. |

---

## 5. Automated Verification

Run voice pipeline automated unit and streaming integration tests:

```bash
pytest apps/api/tests/test_voice_streaming.py -v
```
