# Automotive Diagnostic Assistant — Phases 1 → 5

The repository now includes the reusable diagnostic and voice layers plus a
FastAPI product boundary and Arabic RTL browser client. It still has no durable
user database, authentication, mechanic approval, certification or claim of
production diagnostic accuracy.

| Phase | Question it answers | Output |
|---|---|---|
| **1 — Dataset audit** | Can the raw 10,000-row dataset be trusted? | `data/reports/DATA_AUDIT_REPORT.md` → **NEEDS_MAJOR_REWORK** |
| **2 — Knowledge rebuild** | What can we build that *is* trustworthy? | `data/knowledge/KB_BUILD_REPORT.md` → **READY_FOR_MECHANIC_REVIEW** |
| **2.5 — Safety hardening** | Would this knowledge hurt anyone? | `data/knowledge/PHASE_2_5_VALIDATION_REPORT.md` → **READY_FOR_MECHANIC_VALIDATION** |
| **3 — Diagnostic engine** | Can it hold a useful diagnostic conversation? | `data/reports/PHASE_3_EVALUATION_REPORT.md` → **READY_FOR_VOICE_PHASE** |
| **4 — Voice layer** | Can audio feed the same safe diagnostic engine? | `data/reports/PHASE_4_VOICE_EVALUATION_REPORT.md` → measured honestly by evidence type |
| **5 — Product integration** | Can drivers use text/voice flows through a safe web boundary? | `data/reports/PHASE_5_FINAL_INTEGRATION_REPORT.md` → measured integration evidence and limits |

Phase 1 measured that the dataset's `Diagnosis` and `How to Fix the Problem`
columns were combined at random — a repair addresses its own diagnosis in 52.4%
of rows, versus 51.2% when repairs are shuffled at random within the same
symptom. Phase 2 therefore keeps the one genuinely valuable asset, the 220
Egyptian-Arabic symptom descriptions, and rebuilds the diagnostic knowledge
around them as curated differentials.

## Project overview

This is a voice-first automotive diagnostic assistant designed for Egyptian
Arabic. Drivers can describe a problem by text or audio, continue a
conversation with follow-up questions, and receive cautious next steps. It is
an engineering and research system—not a certified diagnostic device or a
replacement for a professional mechanic.

## Architecture and features

| Layer | What it provides |
|---|---|
| React client | Mobile-friendly Arabic RTL text and voice interface |
| FastAPI boundary | Versioned text/voice routes, validation, rate controls and temporary sessions |
| Voice pipeline | Pluggable STT/TTS, conservative VAD and safety-term preservation |
| Diagnostic engine | Conversational state, hybrid lexical/semantic retrieval and traceable cause ranking |
| Safety layer | Red flags evaluated before retrieval, stop-driving overrides and bounded user checks |
| Knowledge and evaluation | Curated differentials, reproducible indexes, test cases and engineering reports |

The hybrid retrieval-augmented diagnostic flow combines exact Egyptian Arabic
aliases, BM25, semantic similarity, symptom-family agreement and conversation
context. Automotive claims are retrieved from the controlled knowledge base;
the application does not improvise repairs with a generative model.

## Installation and local development

Create and activate a virtual environment, then install the core dependencies:

```bash
python -m venv .venv
# Windows PowerShell: .\.venv\Scripts\Activate.ps1
# Linux/macOS: source .venv/bin/activate
```

```bash
pip install -r requirements.txt
```

Phase 1 — audit the raw workbook (read-only):

```bash
python -m src.data_quality.audit --input "بيانات_أعطال_السيارات_بالعامية.xlsx"
```

Phase 2 — build the knowledge base from the Phase 1 inventory:

```bash
python -m src.knowledge.builder --input data/processed/automotive_faults_cleaned.xlsx
```

Phase 3 — talk to the engine, or evaluate it:

```bash
python -m src.diagnostic.cli --trace
```

```bash
python -m src.diagnostic.cli --query "العربية بتنتش وفي ريحة بنزين" --json
```

```bash
python -m src.diagnostic.evaluation
```

Phase 4 — install optional voice dependencies, process an audio file, or run
the voice evaluation:

```bash
pip install -r requirements-voice.txt
python -m src.voice.cli --input sample.wav --trace
python -m src.voice.evaluation
```

Phase 5 — run the HTTP API and Arabic browser client:

```bash
pip install -r requirements-api.txt -r requirements-voice.txt
uvicorn src.api.main:app --reload --host 127.0.0.1 --port 8000
```

```bash
cd frontend
corepack enable
pnpm install --frozen-lockfile
pnpm dev
```

Open `http://localhost:5173`. For a containerized local deployment use
`docker compose up --build`; the client is then at `http://localhost:8080`.
See `docs/DEPLOYMENT.md` for configuration, health checks and Linux voice
fallbacks.

An optional network-backed, explicitly synthetic benchmark can be reproduced
with `python -m src.voice.synthetic_benchmark --model large-v3 --device cuda`.
It uses temporary audio and never counts its results as real-user accuracy.

The audio CLI accepts WAV, MP3, M4A and FLAC where the installed PyAV/FFmpeg
backend supports the codec. The existing text CLI remains unchanged.

## Tests and production build

```bash
python -m pytest -q
cd frontend
pnpm test
pnpm build
```

All runs are deterministic — the same input produces the same artefacts every
time, including Phase 1's permutation test (seeded from `config.RANDOM_SEED`).

## The one rule that shapes everything

The existing `Diagnosis` and `How to Fix the Problem` columns are **not
trusted**. Every row is checked against a rule-based automotive ontology, and
anything the rules cannot decide is reported as `UNKNOWN` rather than guessed.
No row is ever deleted — questionable records stay in the cleaned dataset with
their flags attached.

## Layout

```
بيانات_أعطال_السيارات_بالعامية.xlsx   original workbook — opened read-only, never modified
data/
  raw/SOURCE_MANIFEST.json            provenance + SHA-256 of the original
  processed/                          cleaned dataset (.xlsx / .csv / .parquet)
  reports/                            audit report, manual review file, statistics
  reports/figures/                    charts
src/data_quality/
  config.py        paths, column names, thresholds, verdict vocabularies
  loader.py        read-only ingestion, provenance hashing, per-cell health flags
  normalize.py     conservative Arabic normalization + internal comparison keys
  ontology.py      component synonyms, expected-repair rules, symptom families
  duplicates.py    exact / normalized / problem duplicates, conflict grouping
  consistency.py   diagnosis↔solution, problem↔diagnosis, service-type checks
  safety.py        provisional safety triage
  scoring.py       row-level quality score and issue codes
  generation.py    templated / synthetic-generation evidence
  reporting.py     Markdown report rendering
  viz.py           charts (Arabic-shaped labels)
  audit.py         orchestrator + CLI
src/knowledge/
  schemas.py           KB entry schema and controlled vocabularies
  families.py          symptom families, subsystems, service routing
  cause_ontology.py    canonical causes (CAUSE_*) with Egyptian names first
  symptom_ontology.py  symptom concepts + transcription-robust part aliases
  question_bank.py     follow-up questions, diagnostic checks, actions
  profiles.py          the curated differentials — the actual knowledge
  classifier.py        deterministic symptom → profile matching
  safety_rules.py      safety levels, stop-driving rules, message templates
  red_flags.py         danger signs that override the primary symptom (2.5)
  review.py            per-axis automated pre-review, approval states (2.5)
  validators.py        schema, referential and contradiction validation
  builder.py           orchestrator + CLI
  export.py            JSON / Excel / Parquet / review queue / report writers
  phase25_export.py    mechanic workbook, review sample (2.5)
  phase25_report.py    changelog and validation report (2.5)
src/diagnostic/
  config.py            weights, thresholds, knowledge policy, backends
  schemas.py           decisions, session state, evidence, candidates
  knowledge_policy.py  approval-aware KB access
  normalizer.py        STT-tolerant Egyptian/MSA/English/latinised input
  intent.py            fault vs maintenance vs out-of-scope
  symptom_matcher.py   independent multi-symptom extraction
  documents.py         retrieval documents built from curated knowledge
  lexical_retrieval.py alias + BM25 signals
  semantic_retrieval.py neural encoder with a deterministic offline fallback
  fusion.py            configurable five-signal score fusion
  retrieval.py         orchestrator + versioned persisted index
  question_effects.py  what each answer does to the differential
  cause_scoring.py     ordinal, traceable cause ranking
  question_selector.py information-gain heuristic and stop conditions
  check_selector.py    hazard gate on user-facing checks
  safety_engine.py     red flags first, effective-safety maximum
  engine.py            the pipeline
  response.py          Egyptian Arabic templates (no generation)
  trace.py             developer trace
  cli.py               internal CLI
  evaluation.py        retrieval / safety / scenario harness
src/voice/
  config.py            central STT/VAD/TTS/privacy configuration
  schemas.py           audio, transcript, safety, TTS and error contracts
  audio.py             read-only decode, mono 16 kHz float normalization
  vad.py               conservative edge-silence removal / no-speech detection
  stt.py               provider interface + lazy faster-whisper backend
  automotive_terms.py  corrections derived from existing aliases/ontologies
  transcript.py        raw + normalized transcript and correction preservation
  safety_terms.py      raw/normalized/alternative red-flag preservation
  tts.py               provider interface + offline Windows and optional voices
  pipeline.py          delegates normalized text to the Phase 3 session engine
  cli.py               audio-file CLI
  evaluation.py        WER/CER and application-specific metric harness
src/api/
  config.py            environment, limits, CORS, session and voice settings
  store.py             in-memory TTL sessions and short-lived response audio
  services.py          delegates text and voice turns to the existing engines
  audio_upload.py      bounded byte-signature validation for browser uploads
  middleware.py        request IDs, safe logs, body limits and rate control
  app.py               FastAPI factory, health/readiness and versioned routes
frontend/               Arabic RTL React/Vite client and browser-facing tests
docs/DEPLOYMENT.md      local, container and platform operations
data/knowledge/        Phase 2 artefacts (KB, inventory, aliases, review queue)
data/index/            versioned retrieval index (rebuilt when the KB changes)
data/evaluation/       curated retrieval and conversation evaluation sets
tests/                 Phase 1 unit tests on synthetic fixtures
tests/knowledge/       Phase 2 ontology, validation and build tests
tests/diagnostic/      Phase 3 engine, retrieval and safety tests
tests/voice/           Phase 4 audio, transcript, safety, pipeline and TTS tests
tests/api/             Phase 5 API, audio, expiry and concurrency tests
```

## Phase 2: how the knowledge is organised

The KB moves from `problem → one diagnosis → one solution` to a differential:

```
symptom → possible causes (common / possible / less_common)
        → discriminating questions
        → diagnostic checks (each flagged user_safe or not)
        → recommended actions → service type → safety level
```

**Profiles, not per-symptom entries.** Fifty ways of saying "the brakes squeal"
do not have fifty different differentials. Knowledge lives in ~56 clinical
profiles; each of the 220 symptoms is matched to the profile it presents. This
keeps the mechanic's review burden proportional to the knowledge, not to the
phrasing, and stops duplicated entries drifting apart.

**Ordinal likelihoods only.** No entry carries a percentage. None of these
orderings is backed by incidence data, and a fabricated number reads as
evidence.

**Safety is a maximum, never a single source.** An entry's level is the highest
of its profile's own level, the floor implied by its safety codes, and the floor
of every *common* cause. A remote possibility cannot inflate a routine symptom;
`critical` and `stop_driving` are equivalent by validation, so the KB can never
say "critical — carry on to a workshop".

**Contradictions fail the build.** A cause whose subsystem cannot produce the
family's symptoms, a brake entry marked `normal`, an unsafe check without a
safety note — all block the build rather than landing in an artefact.

## Phase 2.5: safety hardening

**Safety action beats diagnostic curiosity.** Every `critical` entry opens with
a safety question, not a differential one. A car sitting in the red zone is not
asked whether it overheats in traffic before it is stopped.

**Red flags outrank the primary symptom.** «العربية بتنتش وفي ريحة بنزين» is a
fuel leak, not a misfire. `red_flags.py` matches danger signs over the whole
utterance, independently of the classifier, and
`effective_safety = max(primary, red flag)`. This is also how the KB covers
oil-pressure lamps, steering lock and wheel detachment — none of which appear
in the 220-symptom inventory at all.

**Hazards are fields, not prose.** Each check declares
`requires_engine_running`, `requires_hot_engine_access`,
`requires_vehicle_lifting`, `requires_brake_disassembly`,
`requires_fuel_system_access`, `requires_electrical_measurement` and
`engine_must_be_cold`. A validator can then enforce "hot engine access is never
`user_safe`" — which it cannot do against a sentence buried in Arabic text.

**A stop-driving entry can never say "drive".** Actions carry a `mobility`
field, and `stop_driving` forces every action to `tow_required`,
`roadside_assistance` or `no_movement`. This caught a real contradiction: the
broken-belt entry told the driver to stop and, in the next line, to take the
car to a mechanic.

**Nothing is auto-approved.** `review.py` produces a per-axis opinion;
`AUTO_VALIDATED` means no rule objected, not that a mechanic agreed. Every
entry ships `approval_status = UNREVIEWED` and no code path can change it.

## Design decisions worth knowing

**Two normalization levels.** `normalize_text` produces the stored
`*_normalized` columns and keeps the dialect intact. `comparison_key` is a more
aggressive internal key used only for duplicate detection. Egyptian negation
variants (`مابتسحبش` / `ما بتسحبش` / `مش بتسحب`) are deliberately **not**
merged; an opt-in `apply_negation_equivalence` flag exists for callers that
explicitly want that behaviour.

**Multi-cause symptoms are preserved.** One symptom legitimately has several
causes. Conflict groups are split into `MULTI_CAUSE_SYMPTOM` (kept as-is) and
`LIKELY_DATA_ERROR` (the diagnosis names a system that cannot produce the
symptom). Collapsing the former would inject false confidence.

**Component matching is longest-span-first.** Candidate spans are collected
across all synonyms and a maximal non-overlapping set is chosen, so
`موتور الإزاز` (window regulator motor) wins over the bare `موتور` (engine).

**Generic tags lose to specific ones.** Free text name-drops `الموتور` and
`الفرامل` as scene-setting. `specific_components()` discards those umbrella
tags whenever a concrete part is also named, so unrelated strings cannot appear
to agree.

**Verdicts, not corrections.** `service_type_consistency` flags disagreement;
it never rewrites a label. Automotive facts are not "corrected" without
evidence.

## Encoding

Everything is UTF-8. CSV exports use `utf-8-sig` so Excel on Windows opens
Arabic correctly; `.xlsx` exports go through openpyxl, which is natively
Unicode. Chart labels are reshaped with `arabic-reshaper` + `python-bidi`; if
those are unavailable the charts still render with unshaped labels.

## Phase 3: how the engine reasons

```
input → normalize → intent → symptoms → RED FLAGS → retrieval
      → profile → evidence → cause scoring → question or answer
```

**Red flags run before retrieval, not after.** «العربية بتنتش وفي ريحة بنزين»
is a fuel leak, not a misfire. Spending a turn on spark plugs there would be
the whole product failing at once, so danger signs are matched over the entire
utterance before anything is retrieved.

**Hybrid, not "nearest vector".** Five signals — verbatim alias, BM25, dense
similarity, symptom-family agreement and conversational context — are fused
with configurable weights. An exact alias deliberately outranks a vague
semantic neighbour: "البطارية نامت" must go to the battery.

**Three different confidences, three different names.** `match_confidence` is
how sure we are we understood the words. `confidence_band` is how a cause ranks
against its siblings. `knowledge_status` is whether a mechanic approved the
knowledge. Merging them would let "we matched the text well" read as "this is
the fault".

**Ordinal scores, never probabilities.** A cause starts at the base its KB
likelihood earns and every answer nudges it by a named amount. Each nudge is
recorded, so a ranked cause always explains itself.

**It stops.** Three questions maximum, and fewer when one cause pulls ahead or
no remaining question would change the ranking.

**It refuses.** Vague input, out-of-scope requests and maintenance questions
exit the pipeline as their own decision types rather than being forced into the
nearest fault profile.

**The embedding backend degrades gracefully.** `auto` prefers a locally cached
multilingual sentence encoder and falls back to a seeded character-n-gram TF-IDF
+ SVD encoder that needs no download. Tests exercise both, and never touch the
network.

## Phase 4: voice architecture and setup

```text
audio file → decode/mono 16 kHz → conservative VAD → pluggable STT
           → transcript confidence (not diagnostic confidence)
           → automotive normalization + safety preservation
           → existing DiagnosticEngine.process(session_id, text)
           → existing Egyptian-Arabic response → pluggable TTS
```

There is still exactly one diagnostic source of truth. The voice layer may
preserve a danger phrase or request `SAFETY_CLARIFICATION_REQUIRED` when a
low-confidence word could change safety behavior. It cannot downgrade a Phase
3 safety verdict, change `stop_driving=true` to false, rank causes or maintain a
second conversation state.

`faster-whisper` is loaded lazily. The default model is `small` on CUDA and
`base` on CPU; both model and compute type can be changed with CLI flags or
`VOICE_STT_MODEL`, `VOICE_STT_DEVICE` and `VOICE_STT_COMPUTE_TYPE`. CUDA is used
only when a device is actually visible, otherwise construction falls back to
CPU. Model files stay in the provider's standard cache and are not committed.

On Windows, the default TTS backend is the offline `System.Speech` service.
Arabic quality depends on the voices installed in Windows. The optional
`edge-tts` backend provides an Egyptian Arabic voice (`ar-EG-SalmaNeural`) but
requires network access. On other platforms, `pyttsx3` can use a locally
installed system voice. TTS failure never removes the text decision.

Examples:

```bash
python -m src.voice.cli --input sample.wav
python -m src.voice.cli --input sample.m4a --model medium --device cuda --trace
python -m src.voice.cli --input sample.flac --no-tts --json
python -m src.voice.cli --input sample.mp3 --tts-provider edge-tts --tts-voice ar-EG-SalmaNeural
```

Microphone capture has an abstraction but is intentionally not a mandatory
dependency in Phase 4; the CLI reports a clean fallback instruction for
`--microphone`.

Privacy defaults are strict: source audio is opened read-only, no audio copy is
saved, and no transcript is persisted. `--debug-save-audio` and
`--debug-save-transcript` are explicit opt-ins. Generated response audio is a
presentation artifact and may be directed with `--tts-output`.

The voice evaluation manifest is in `data/evaluation/voice_eval/`. Its report
separates `REAL_RECORDED_AUDIO`, `SYNTHETIC_AUDIO` and `TEXT_ROBUSTNESS`; an
empty recorded corpus is reported as zero, never converted into a claimed STT
accuracy. Ordinary tests use mock STT/TTS providers and do not require network
or a GPU.

The measured synthetic benchmark uses `large-v3`. Smaller development models
are faster, but may truncate extremely short one-syllable replies; the voice
layer deliberately does not guess a missing negation or map an ambiguous sound
to “yes.”

## Status and what this is not

The automotive knowledge base has not yet been validated by a qualified
mechanic. Real-world Egyptian driver voice evaluation is still pending. The
knowledge base is `READY_FOR_MECHANIC_VALIDATION`, **not** production-ready and
**not** mechanic-approved. 49 entries sit at P0, 14 of them tell the driver to stop the car, and
`data/knowledge/mechanic_validation_workbook.xlsx` has empty `mechanic_status`,
`mechanic_notes`, `mechanic_name` and `review_date` columns waiting for that
sign-off. `review_sample.xlsx` is a 24-entry balanced slice for a fast sanity
pass before the full review.

The Phase 3 engine retrieves, ranks and converses, but it never generates
mechanical claims: causes, checks, questions, safety wording and service routes
all come from the curated KB, and responses are fixed Arabic templates. The
optional LLM adapter is off by default and the engine is complete without it.

Phase 5 adds a FastAPI boundary and an Arabic RTL browser client. Sessions are
temporary in-memory state with TTL expiry; uploads are removed after each
request and generated response audio uses short-lived references. There is no
authentication, durable user storage, mechanic validation or claim of
production diagnostic accuracy. The API and UI orchestrate the Phase 3 engine
and Phase 4 voice pipeline; neither contains a second diagnostic system.

## Read next

- `data/reports/DATA_AUDIT_REPORT.md` — Phase 1 findings, every number
  reproducible from `data/reports/audit_statistics.json`.
- `data/knowledge/KB_BUILD_REPORT.md` — Phase 2 coverage, safety distribution
  and review queue, reproducible from `data/knowledge/kb_validation.json`.
- `data/knowledge/PHASE_2_5_VALIDATION_REPORT.md` — Phase 2.5 findings, fixes
  and readiness verdict, reproducible from
  `data/knowledge/automated_review.json`.
- `data/knowledge/KB_CHANGELOG.md` — every knowledge change with the rule or
  test that motivated it.
- `data/reports/PHASE_3_EVALUATION_REPORT.md` — retrieval, safety and
  conversation metrics, with the failing cases listed rather than hidden.
- `data/reports/PHASE_4_VOICE_EVALUATION_REPORT.md` — voice/text evaluation,
  evidence-type separation, measured safety preservation and limitations.
