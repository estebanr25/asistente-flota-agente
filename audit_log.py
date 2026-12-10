"""
Append-only JSONL audit log.

Each event is a single-line JSON object written to data/audit.jsonl.
The log is append-only by design — records are never modified or deleted,
supporting compliance traceability requirements (Ley 1581, Art. 17).

Security rules enforced here:
  • Never log the ANTHROPIC_API_KEY or any secret.
  • Never log unmasked cédulas or phone numbers.
    Tool inputs that reach this module must already have been masked
    by security.mask_pii() or must only contain non-PII fields
    (placa, tipo, prioridad) — callers are responsible for this.
  • Log the placa and event type, not full free-text descriptions
    (descriptions could embed PII inadvertently).
"""
import json
import os
from datetime import datetime, timezone

AUDIT_LOG_PATH = os.getenv("AUDIT_LOG_PATH", "data/audit.jsonl")


def log_event(event: str, **fields) -> None:
    """
    Appends one JSON record to the audit log.

    Args:
        event: short uppercase identifier, e.g. "TURN_START", "HITL_REJECTED".
        **fields: additional key-value pairs.  Callers must NOT pass secrets or
                  unmasked PII.  Any value that is not JSON-serialisable by
                  default is coerced to str.

    Thread-safety: a single append() on CPython is atomic for small payloads,
    which is sufficient for this single-process demo.  In production, use a
    proper logging sink (e.g. structured logger → CloudWatch / Datadog).
    """
    record = {
        "ts": datetime.now(timezone.utc).isoformat(),
        "event": event,
        **fields,
    }
    os.makedirs(os.path.dirname(AUDIT_LOG_PATH), exist_ok=True)
    with open(AUDIT_LOG_PATH, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")
