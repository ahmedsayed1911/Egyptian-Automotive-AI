# Phase 5 deployment and operations

This application has two processes: a FastAPI backend and a static React client.
Sessions live only in backend memory and expire after 60 minutes by default. No
conversation database is configured.

## Local development

Use Python 3.11–3.14 and Node.js 22 or newer. From the project root:

```bash
python -m venv .venv
source .venv/bin/activate          # Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -r requirements.txt -r requirements-api.txt -r requirements-voice.txt
cp .env.example .env               # Windows PowerShell: Copy-Item .env.example .env
uvicorn src.api.main:app --reload --host 127.0.0.1 --port 8000
```

In a second terminal:

```bash
cd frontend
corepack enable
pnpm install --frozen-lockfile
pnpm dev
```

Open `http://localhost:5173`. The API documentation is at
`http://localhost:8000/docs`. `/health` reports all components; `/ready` returns
failure only when the core diagnostic engine cannot serve requests.

## Docker Compose

```bash
docker compose build
docker compose up -d
docker compose ps
curl http://localhost:8080/ready
```

Open `http://localhost:8080`. To stop the app:

```bash
docker compose down
```

The named `whisper-cache` volume contains model files only. Remove it separately
with `docker volume rm` only when you intentionally want to download the model
again. Conversation state and uploaded audio are never placed in that volume.

## Configuration and knowledge policy

Copy `.env.example` to `.env` and change values there. Development requires
`ALLOW_UNREVIEWED_KNOWLEDGE=true` because the current knowledge base has not been
reviewed by a qualified mechanic. That switch allows retrieval; it does not
promote the knowledge. Every affected result remains
`knowledge_status=UNVALIDATED`.

Do not deploy with a wildcard CORS origin. Set `APP_CORS_ORIGINS` to the exact
client origins. The boundary enforces message, body, audio size, decoded audio
duration, and in-memory rate limits. The supplied Nginx layer also limits by
the browser IP before proxying. If the API is exposed directly, add TLS, an
upstream identity/rate-control layer, and a trusted reverse-proxy policy.

One backend worker is intentional for the default in-memory session store.
Multiple workers would create isolated session maps. Horizontal scaling needs
a shared store implementation before it is enabled; the diagnostic engine does
not need to change.

## Voice behavior by platform

- STT uses `faster-whisper` lazily. The first real voice request may download
  the configured model if it is absent. Ordinary tests never do this.
- Windows can use offline `System.Speech` with
  `VOICE_TTS_PROVIDER=system`; Arabic quality depends on installed voices.
- Linux does not provide `System.Speech`. The image includes `espeak-ng` and
  defaults to `pyttsx3`; voice quality and Arabic availability depend on the
  image/host. `edge-tts` is an optional network fallback.
- Keep `VOICE_TTS_ENABLED=false` when speech output is unnecessary. Text
  decisions remain available when STT or TTS is degraded.

Generated response audio uses opaque short-lived references, is removed after
expiry or process shutdown, and is never embedded in JSON. Uploaded source
audio is removed immediately after each request.

## Verification

```bash
python -m pytest tests -q
cd frontend && pnpm test && pnpm build
```

For a container smoke test, confirm `/ready`, create a session through
`POST /api/v1/sessions`, and send a text turn before enabling external traffic.
