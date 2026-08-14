"""Reusable voice layer for the automotive diagnostic engine.

The package deliberately contains no diagnostic logic.  It converts audio to
carefully preserved text, delegates that text to :mod:`src.diagnostic`, and
optionally renders the resulting Arabic response as speech.
"""

from .config import VoiceConfig
from .pipeline import VoicePipeline
from .schemas import VoicePipelineResult

__all__ = ["VoiceConfig", "VoicePipeline", "VoicePipelineResult"]
