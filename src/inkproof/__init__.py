"""InkProof. Visual evidence for reviewing a transcription."""

__version__ = "0.1.0"

from .engine import verify
from .report import Report

__all__ = ["Report", "verify", "__version__"]
