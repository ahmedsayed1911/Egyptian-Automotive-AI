# Egyptian Automotive AI

**Voice-first automotive diagnostic assistant for Egyptian Arabic**

[![GitHub Actions](https://github.com/ahmedsayed1911/Egyptian-Automotive-AI/actions/workflows/ci.yml/badge.svg)](https://github.com/ahmedsayed1911/Egyptian-Automotive-AI/actions/workflows/ci.yml)
![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115%2B-009688?logo=fastapi&logoColor=white)
![React 19](https://img.shields.io/badge/React-19-61DAFB?logo=react&logoColor=111111)
![TypeScript](https://img.shields.io/badge/TypeScript-5.7%2B-3178C6?logo=typescript&logoColor=white)
![faster-whisper](https://img.shields.io/badge/STT-faster--whisper-6C63FF)

Egyptian Automotive AI is a voice-first, conversational automotive diagnostic
assistant designed primarily for Egyptian Arabic. Instead of mapping one
symptom to one fixed answer, it builds a differential diagnosis, asks targeted
follow-up questions, updates candidate causes, and detects safety-critical
conditions before normal diagnostic questioning.

The baseline runs locally without a paid LLM or cloud vector database. It
combines structured automotive knowledge, deterministic reasoning, hybrid
retrieval, FastAPI, and a responsive React/TypeScript RTL interface.

> [!IMPORTANT]
> This is a technical prototype and preliminary decision-support assistant.
> Its automotive knowledge base is `UNVALIDATED_BY_MECHANIC`. Results describe
> possible causes—not confirmed faults—and professional mechanical inspection
> is still required.

| Knowledge | Retrieval | Safety evaluation | Verification |
|---|---|---|---|
| 220 canonical symptoms | 88.52% Top-1 | 100% critical red-flag recall | 787 Python tests |
| 56 diagnostic profiles | 98.36% Top-3 recall | 100% stop-driving accuracy | 10 frontend tests |
| 101 causes / 1,273 mappings | 0.9344 MRR | 0 false critical escalations | GitHub Actions passing |

## Contents

- [Demo](#demo)
- [How it behaves](#how-it-behaves)
- [Key features](#key-features)
- [Why this is not another RAG chatbot](#why-this-is-not-another-rag-chatbot)
- [Architecture](#architecture)
- [Data quality and knowledge](#data-quality-and-knowledge)
- [Safety engineering](#safety-engineering)
- [Results](#results)
- [Tech stack](#tech-stack)
- [Run locally](#run-locally)
- [API and CLI](#api-and-cli)
- [Testing](#testing)
- [Privacy](#privacy)
- [Limitations](#limitations)
- [Roadmap](#roadmap)
- [Repository structure](#repository-structure)
- [Engineering journey](#engineering-journey)
- [Author](#author)

## Demo

The screenshots below were captured from the existing local application. They
show the production UI behavior; no demo-specific application logic or personal
data was added.

### Conversational differential diagnosis

![Egyptian Arabic diagnostic conversation showing a follow-up question and ranked possible causes](docs/assets/chat-demo.png)

### Safety-first escalation

![Critical fuel-smell alert instructing the driver not to continue driving](docs/assets/safety-alert.png)

### Responsive mobile RTL layout

<p align="center">
  <img src="docs/assets/mobile-rtl.png" width="390" alt="Mobile right-to-left layout with voice and text controls">
</p>

## How it behaves

### Differential diagnosis example

The assistant treats ranked causes as possibilities and asks for evidence that
can separate them.

<div dir="rtl">
  <p><strong>السائق:</strong> العربية بتنتش ومش بتسحب</p>
  <p><strong>المساعد:</strong> محتاج أعرف حاجة الأول. النتشة بتحصل والعربية باردة، ولا بعد ما تسخن، ولا في الحالتين؟</p>
  <p><strong>السائق:</strong> بعد ما تسخن ولمبة Check Engine منورة</p>
  <p><strong>المساعد:</strong> الأسباب المحتملة حاليًا تشمل كويلات الإشعال، البوجيهات، والبخاخات. الترتيب مبدئي حسب وصفك، مش تشخيص مؤكد ولا بديل عن الفحص.</p>
</div>

The exact ranking is updated from the active diagnostic profile and accumulated
conversation evidence. It is not presented as a probability or confirmed
repair.

### Critical safety example

<div dir="rtl">
  <p><strong>السائق:</strong> العربية بتنتش وفي ريحة بنزين قوية</p>
  <p><strong>المساعد:</strong> ⚠️ الحالة دي ماينفعش تكمل بيها سواقة. ريحة بنزين قوية معناها احتمال تسريب وقود. أوقف بعيد عن أي مصدر نار وابعد عن العربية واطلب متخصص.</p>
</div>

The fuel-smell red flag overrides the ordinary misfire conversation. The system
returns a critical safety decision and `stop_driving=true` before asking
diagnostic follow-up questions.

## Key features

**Language and interaction**

- Text and voice input across Egyptian Arabic, MSA, English, and mixed
  Arabic-English phrasing.
- Automotive-aware transcript normalization, alias matching, code switching,
  and negation/safety-term preservation.
- Pluggable faster-whisper STT and local or optional network-backed TTS.

**Diagnostic reasoning**

- Multi-turn differential diagnosis with structured session state.
- Hybrid retrieval using exact aliases, BM25-style lexical signals, semantic
  similarity, symptom-family agreement, and conversation context.
- Evidence-aware cause scoring, follow-up question selection, and cause
  re-ranking rather than one-shot answers.

**Safety**

- Red flags evaluated before ordinary retrieval and questioning.
- Critical stop-driving escalation, multi-symptom safety overrides, and
  filtering of checks that are not safe for a driver to perform.
- Separate confidence concepts for language matching, cause ranking, and
  knowledge validation.

**Product**

- FastAPI backend with versioned routes, validation, bounded uploads, request
  controls, readiness checks, and temporary sessions.
- Responsive React 19 + TypeScript Arabic RTL frontend with text, recording,
  safety, ranked-cause, and vehicle-context interfaces.
- Reproducible data artifacts, Docker/Compose packaging, automated tests, and
  GitHub Actions.

## Why this is not another RAG chatbot

A conventional RAG chatbot often follows a short path:

~~~text
query → retrieve chunks → send context to an LLM → generate an answer
~~~

This project uses retrieval as one signal inside a constrained diagnostic
workflow:

~~~text
input
  → language and symptom understanding
  → safety red-flag scan
  → hybrid retrieval
  → diagnostic profile
  → candidate causes
  → structured conversation state
  → targeted question
  → evidence update
  → cause re-ranking
  → safe checks or professional referral
~~~

Automotive claims, questions, safety wording, checks, and service routes come
from a controlled knowledge base. The core engine does not depend on a
generative model to invent mechanical advice, and the optional LLM adapter is
off by default.

## Architecture

~~~mermaid
flowchart TD
    A["Text: Egyptian Arabic, MSA, English, or mixed"] --> E["Normalization + intent + symptom extraction"]
    B["Voice input"] --> C["faster-whisper STT"]
    C --> D["Automotive transcript correction + safety-term preservation"]
    D --> E

    E --> F["Safety red-flag scan"]
    F -->|Critical| G["Immediate safety decision"]
    F -->|Continue| H["Hybrid retrieval"]

    H --> I["Diagnostic profile + candidate causes"]
    I --> J["Conversation state"]
    J --> K["Cause scoring + evidence updates"]
    K --> L["Question and safe-check selector"]
    L --> M["Diagnostic decision"]

    G --> N["FastAPI boundary"]
    M --> N
    M --> P["TTS response"]
    N --> O["React + TypeScript RTL client"]
~~~

### Input understanding

The normalizer preserves the meaning of Egyptian dialect while recognizing
MSA, English automotive terms, Latinized spellings, and mixed-language input.
Independent symptom extraction allows a danger phrase to coexist with the
driver's primary complaint.

### Retrieval

The retriever fuses verbatim aliases, lexical scoring, semantic embeddings,
symptom-family signals, and conversation context. A locally cached multilingual
Sentence Transformer is preferred when available; a deterministic character
n-gram TF-IDF + SVD backend provides a no-download fallback.

### Reasoning

The engine maintains structured state per session. Answers apply named evidence
effects to candidate causes, the question selector chooses a useful remaining
discriminator, and the engine stops when additional questioning is unlikely to
change the decision.

### Safety

Red flags run before normal diagnostic retrieval. Effective safety is the
maximum of profile safety, safety-code floors, common-cause risk, and
cross-cutting red flags. Checks declare machine-readable hazards so unsafe
driver actions can be removed.

### Voice

Audio—including browser-native WebM/Opus and Ogg/Opus—is decoded, normalized to
mono 16 kHz, passed through conservative voice activity detection, and
transcribed by faster-whisper. Automotive corrections
preserve both raw and normalized transcripts, while a dedicated safety pass
protects red flags and negation before the same diagnostic engine handles the
turn. TTS failure never removes the text response.

## Data quality and knowledge

### The data-quality story

The project began with an approximately 10,000-row Arabic automotive dataset.
The audit found useful language coverage but unreliable diagnosis-to-solution
relationships:

| Audit finding | Measured value |
|---|---:|
| Rows | 10,000 |
| Unique symptom descriptions | 220 |
| Unique diagnoses | 22 |
| Unique solutions | 22 |
| Repairs that did not address their paired diagnosis | 4,762 (47.62%) |

Rather than treating those labels as mechanical ground truth or blindly putting
the dataset into a RAG pipeline, the project retained the 220 useful Egyptian
Arabic symptom descriptions and rebuilt the knowledge layer around curated
differentials. The original rows remain available for reproducibility and
audit; they are not silently corrected or presented as trusted labels.

See the [Phase 1 data audit](data/reports/DATA_AUDIT_REPORT.md) for the full
method and measurements.

### Structured knowledge base

| Property | Value |
|---|---:|
| Canonical symptom descriptions | 220 |
| Curated diagnostic profiles | 56 |
| Distinct causes | 101 |
| Symptom-to-cause mappings | 1,273 |
| Average causes per symptom | 5.79 |
| Mechanic-approved entries | 0 |

Multiple symptom phrasings share a profile, and one symptom can map to several
possible causes. For example, `العربية بتنتش` may involve spark plugs,
ignition coils, fuel pressure, injectors, intake leaks, or air-measurement
sensors. Follow-up questions and accumulated evidence are used to distinguish
them.

The Phase 3 retrieval index currently contains all 220 symptoms and 51
retrievable profiles under its development knowledge policy; the underlying
knowledge base contains 56 curated profiles.

## Safety engineering

Safety is a first-class subsystem rather than a disclaimer appended to a
generated answer.

- Fuel smell, brake loss, red-zone overheating, oil-pressure warnings,
  engine-bay smoke, steering loss, and wheel-detachment signs can trigger
  immediate escalation.
- Red flags scan the complete utterance, so `العربية بتنتش وفي ريحة بنزين` is
  treated as a possible fuel leak before it is treated as a misfire.
- Critical entries cannot recommend continued driving; permitted actions are
  restricted to stopping, roadside help, or towing.
- Each diagnostic check declares hazards such as hot-engine access, lifting,
  brake disassembly, fuel access, electrical measurement, or a running engine.
- Safety metrics below come from curated regression sets, not field validation
  or a claim of real-world accident prevention.

## Results

### Diagnostic and safety evaluation

| Metric | Result | Evidence scope |
|---|---:|---|
| Top-1 profile retrieval accuracy | 88.52% | 61 labelled-profile cases |
| Top-3 recall | 98.36% | 61 labelled-profile cases |
| Top-5 recall | 98.36% | 61 labelled-profile cases |
| Mean reciprocal rank | 0.9344 | Labelled-profile cases |
| Family accuracy | 96.81% | 94 labelled-family cases |
| Deterministic conversation scenarios | 29 / 30 (96.67%) | Curated scenarios |
| Red-flag recall | 100% | 22 curated red-flag cases |
| Critical red-flag recall | 100% | 21 curated critical cases |
| Stop-driving accuracy | 100% | Curated safety cases |
| False critical escalations | 0 / 69 benign cases | Curated benign cases |
| Python tests | 787 passed | Local and GitHub Actions |
| Frontend tests | 10 passed | Vitest |
| Frontend production build | Passed | TypeScript + Vite |

These are deterministic evaluation-set measurements. They are not claims of
100% diagnostic accuracy in real vehicles.

### Voice evaluation using synthetic audio

| Metric | Result |
|---|---:|
| Synthetic Egyptian Arabic samples | 29 |
| Text robustness cases | 57 |
| STT backend and measured model | faster-whisper / large-v3 |
| Synthetic WER | 9.43% |
| Synthetic CER | 2.59% |
| Automotive concept recall | 100% |
| Red-flag preservation recall | 100% |
| Critical red-flag preservation recall | 100% |
| Negation preservation accuracy | 100% |
| Diagnostic safety preservation | 100% |

> **Voice limitation:** Voice metrics were measured primarily using synthetic
> Egyptian Arabic audio. Real human-recorded Egyptian-driver evaluation is
> still pending. There are currently zero real-recorded samples in the voice
> evaluation corpus.

Development defaults are `small` on CUDA and `base` on CPU. The published
synthetic benchmark used Whisper `large-v3` on CUDA/float16 and must not be
interpreted as real-user STT accuracy.

Detailed evidence:

- [Phase 3 diagnostic evaluation](data/reports/PHASE_3_EVALUATION_REPORT.md)
- [Phase 4 voice evaluation](data/reports/PHASE_4_VOICE_EVALUATION_REPORT.md)
- [Phase 5 final integration report](data/reports/PHASE_5_FINAL_INTEGRATION_REPORT.md)

## Tech stack

| Area | Technologies |
|---|---|
| AI and NLP | Python, hybrid retrieval, optional Sentence Transformers, scikit-learn TF-IDF/SVD fallback, faster-whisper |
| Diagnostic core | Structured JSON knowledge base, deterministic evidence scoring, conversational state, safety rules |
| Backend | FastAPI, Pydantic, Uvicorn, python-multipart |
| Voice | PyAV, faster-whisper, Windows System.Speech, pyttsx3, optional edge-tts |
| Frontend | React 19, TypeScript, Vite, Lucide React, Arabic RTL CSS |
| Data | Pandas, NumPy, Excel, JSON, CSV, Parquet |
| Testing | Pytest, Vitest, Testing Library, jsdom |
| Infrastructure | Docker, Docker Compose, Nginx, GitHub Actions |

## Run locally

### Requirements

- Python 3.12
- Node.js 22
- pnpm 11.19
- FFmpeg/PyAV support for compressed voice formats
- Optional: CUDA for faster local STT

### Windows setup

~~~powershell
git clone https://github.com/ahmedsayed1911/Egyptian-Automotive-AI.git
cd Egyptian-Automotive-AI

py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1

python -m pip install --upgrade pip
pip install -r requirements.txt
pip install -r requirements-api.txt
pip install -r requirements-voice.txt
~~~

The default development policy allows the explicitly unreviewed knowledge base
and stamps responses as unvalidated. Review [`.env.example`](.env.example) for
runtime settings; keep real environment values outside Git.

### Run the backend

`src.api.main` is the ASGI entry point:

~~~powershell
uvicorn src.api.main:app --reload --host 127.0.0.1 --port 8000
~~~

Health and API documentation:

- Health: [http://127.0.0.1:8000/health](http://127.0.0.1:8000/health)
- Readiness: [http://127.0.0.1:8000/ready](http://127.0.0.1:8000/ready)
- Swagger/OpenAPI: [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)

### Run the frontend

Open a second PowerShell window:

~~~powershell
cd frontend
corepack enable
pnpm install --frozen-lockfile
pnpm dev
~~~

Open [http://localhost:5173](http://localhost:5173).

### Docker Compose

~~~powershell
docker compose up --build
~~~

The browser client is available at
[http://localhost:8080](http://localhost:8080). The Compose configuration uses
CPU STT with the `base` model by default and stores model downloads in a named
cache volume. GPU acceleration requires an NVIDIA container runtime and
deployment-specific Compose configuration; it is not enabled by default.

The Compose configuration has been validated, but this documentation update did
not execute the images because the local Docker daemon was unavailable. Runtime
behavior therefore depends on the target Docker installation. See the
[deployment guide](docs/DEPLOYMENT.md) for environment, health-check, proxy, and
platform notes.

## API and CLI

### Text API example

Create a session and send one Egyptian Arabic message:

~~~powershell
$session = Invoke-RestMethod `
  -Method Post `
  -Uri "http://127.0.0.1:8000/api/v1/sessions"

$body = @{
  message = "العربية بتنتش ومش بتسحب"
} | ConvertTo-Json

Invoke-RestMethod `
  -Method Post `
  -Uri "http://127.0.0.1:8000/api/v1/sessions/$($session.session_id)/chat" `
  -ContentType "application/json; charset=utf-8" `
  -Body $body
~~~

FastAPI exposes the complete interactive contract at `/docs`, including
session, vehicle-context, voice-upload, state, reset, and short-lived audio
routes.

### Diagnostic CLI

~~~powershell
python -m src.diagnostic.cli --query "العربية بتنتش ومش بتسحب"
python -m src.diagnostic.cli --query "العربية بتنتش وفي ريحة بنزين" --json
python -m src.diagnostic.cli --trace
~~~

### Voice CLI

~~~powershell
python -m src.voice.cli --input sample.wav
python -m src.voice.cli --input sample.m4a --model medium --device cuda --trace
python -m src.voice.cli --input sample.mp3 --no-tts --json
~~~

Source audio is read without modifying it. WAV, MP3, M4A, and FLAC support
depends on the installed PyAV/FFmpeg backend.

## Testing

### Python

~~~powershell
python -m pytest -q
~~~

Current verified result: **787 passed**.

### Frontend

~~~powershell
cd frontend
pnpm test
pnpm build
~~~

Current verified result: **10 tests passed** and the production build passed.
The same Python and frontend gates run in
[GitHub Actions](https://github.com/ahmedsayed1911/Egyptian-Automotive-AI/actions/workflows/ci.yml).

## Privacy

- Uploaded audio is processed through a temporary file and removed after the
  request; audio and transcripts are not persisted by default.
- Conversation state uses an in-memory TTL store. It is temporary, single-node
  state rather than a durable user profile.
- Generated response audio uses short-lived references and private/no-store
  cache headers.
- Secrets and deployment values are environment variables; `.env` files are
  ignored while `.env.example` documents available settings.
- Whisper and embedding weights use provider caches and are not stored in Git.

## Limitations

- **Mechanic validation:** all 220 knowledge entries still require review by a
  qualified mechanic. The system is not certified or mechanic-approved.
- **Real voice evidence:** no real human-recorded Egyptian-driver corpus has
  been evaluated; current WER/CER comes from synthetic audio.
- **SC02 multi-turn limitation:** starter-motor evidence in scenario `SC02`
  does not yet improve the starter cause score or rank, exposing a
  profile/evidence re-selection gap.
- **Generic AC cooling:** `التكييف مش بيبرد` currently asks for more
  information instead of confidently selecting a specific AC cooling profile.
- **Retrieval misses:** seven documented Phase 3 retrieval misses remain,
  including one expected profile absent from the Top-5.
- **Production platform:** authentication, durable/shared sessions,
  multi-worker coordination, fleet isolation, and distributed rate limiting
  are outside the current prototype.

These limitations are tracked openly so evaluation results remain useful and
the system can improve without overstating readiness.

## Roadmap

- Qualified-mechanic review, corrections, and approval workflow.
- Real Egyptian-driver recordings across noise, device, age, and dialect
  conditions.
- Improved multi-turn profile re-selection and `SC02` starter evidence.
- Expanded generic and vehicle-specific air-conditioning diagnostics.
- Vehicle-specific knowledge with model/year/engine applicability boundaries.
- Broader real-world retrieval, conversation, and safety evaluation.
- Optional Redis-backed shared session and rate-limit state for production.
- A mobile application after the web and voice behavior is field-validated.

## Repository structure

~~~text
.
├── src/
│   ├── data_quality/   # dataset audit and reproducible reporting
│   ├── knowledge/      # structured KB construction and validation
│   ├── diagnostic/     # retrieval, conversation, cause ranking, safety
│   ├── voice/          # audio, VAD, STT, normalization, TTS
│   └── api/            # FastAPI boundary and temporary session services
├── frontend/           # React + TypeScript Arabic RTL client
├── data/
│   ├── knowledge/      # KB, review workbooks, validation artifacts
│   ├── index/          # reproducible retrieval index
│   ├── evaluation/     # retrieval, conversation, and voice definitions
│   └── reports/        # measured results and engineering reports
├── tests/              # Python unit, safety, retrieval, voice, and API tests
├── docs/               # deployment guide and portfolio assets
├── Dockerfile
└── docker-compose.yml
~~~

## Engineering journey

| Phase | Outcome |
|---|---|
| Phase 1 — Dataset audit | Measured the original dataset's useful language coverage and unreliable mechanical labels. |
| Phase 2 — Knowledge reconstruction | Rebuilt the domain layer around 220 symptoms, structured differentials, questions, checks, and actions. |
| Phase 2.5 — Safety hardening | Added cross-cutting red flags, stop-driving invariants, hazard fields, and mechanic-review gates. |
| Phase 3 — Diagnostic engine | Built hybrid retrieval, conversational state, cause ranking, question selection, evaluation, and CLI tools. |
| Phase 4 — Voice | Added pluggable STT/TTS, VAD, automotive transcript correction, safety preservation, and separated evidence types. |
| Phase 5 — Product integration | Added FastAPI, the React RTL client, deployment packaging, concurrency tests, and end-to-end verification. |

## License

[MIT](LICENSE) for the source code in this repository.

The bundled automotive data under `data/` is retained for reproducibility and
audit of the knowledge-reconstruction work described above; it is not covered
by the MIT grant and keeps whatever terms apply to it at source. This project
is an engineering demonstration, not a substitute for a qualified mechanic.

## Author

**Ahmed Sayed**

GitHub: [@ahmedsayed1911](https://github.com/ahmedsayed1911)

---

For detailed methodology and failure analysis, start with the
[Phase 3](data/reports/PHASE_3_EVALUATION_REPORT.md),
[Phase 4](data/reports/PHASE_4_VOICE_EVALUATION_REPORT.md), and
[Phase 5](data/reports/PHASE_5_FINAL_INTEGRATION_REPORT.md) reports.
