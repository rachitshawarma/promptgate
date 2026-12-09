"""Protection: typed redaction, character-level LDP, and the confidence gate."""

from app.protect.gate import GateResult, SpanResult, apply_gate
from app.protect.ldp import make_rng, perturb_text
from app.protect.redact import Redactor, restore

__all__ = ["GateResult", "Redactor", "SpanResult", "apply_gate", "make_rng", "perturb_text", "restore"]
