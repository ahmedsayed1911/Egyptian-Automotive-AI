"""Phase 3 — hybrid retrieval and conversational diagnostic engine.

The reasoning layer that will power the future assistant. It is *hybrid* on
purpose:

* deterministic rules own safety, red flags, stop-driving and cause constraints
* retrieval owns understanding what the driver said
* the conversation engine owns evidence, question choice and re-ranking
* an LLM, if present at all, owns wording only

The structured knowledge base is the source of mechanical truth. Nothing in
this package may invent a cause, a repair or a safety verdict.

No STT, TTS, HTTP API or frontend lives here — that is Phase 4.
"""

__version__ = "3.0.0"
