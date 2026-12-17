"""InkProof. Visual evidence for reviewing a transcription."""

__version__ = "0.1.0"

from .audit import audit
from .duel import duel
from .engine import verify
from .intervention import transfer_test
from .lattice import predict_mark
from .refit import refit
from .report import Report
from .window import inspect_window, sufficient_window

__all__ = [
    "audit",
    "predict_mark",
    "refit",
    "Report",
    "duel",
    "verify",
    "sufficient_window",
    "inspect_window",
    "transfer_test",
    "__version__",
]
