"""
Append-only JSONL audit log.

Each event is a single-line JSON object written to data/audit.jsonl.
The log is append-only by design — records are never modified or deleted,
supporting compliance traceability requirements (Ley 1581, Art. 17).

Security rules enforced here:
  • Never log the ANTHROPIC_API_KEY or any secret.
  • Free-text fields (query, descripcion) are passed through mask_pii()
    at the boundary here, so callers do not need to remember to mask them.
    Structured fields (placa, tipo, prioridad) contain no PII by definition.
  • The import of security is local to avoid a circular import — audit_log
    is imported by security.py indirectly, so the import is deferred to
    call time.
"""
import json
import os
from datetime import datetime, timezone

AUDIT_LOG_PATH = os.getenv("AUDIT_LOG_PATH", "data/audit.jsonl")

# Fields whose string values must be passed through mask_pii() before writing.
_FREE_TEXT_FIELDS = {"query", "descripcion"}


def log_event(event: str, **fields) -> None:
    """
    Appends one JSON record to the audit log.

    Free-text fields named in _FREE_TEXT_FIELDS are automatically masked
    with security.mask_pii() before writing, so cédulas and phone numbers
    never appear in the log even if the caller forgets to mask them.

    Args:
        event:    short identifier, e.g. "turn_start", "hitl_rejected".
        **fields: key-value pairs to include. Non-JSON-serialisable values
                  are coerced to str.

    Thread-safety: a single file.write() on CPython with the GIL is atomic
    for small payloads — sufficient for this single-process demo.  In
    production, use a structured logging sink (CloudWatch, Datadog, Splunk).
    """
    from security import mask_pii  # deferred to avoid circular import

    masked_fields = {
        k: mask_pii(str(v)) if k in _FREE_TEXT_FIELDS and v is not None else v
        for k, v in fields.items()
    }

    record = {
        "ts": datetime.now(timezone.utc).isoformat(),
        "event": event,
        **masked_fields,
    }
    os.makedirs(os.path.dirname(AUDIT_LOG_PATH), exist_ok=True)
    with open(AUDIT_LOG_PATH, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")
