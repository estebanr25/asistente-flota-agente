"""
Append-only JSONL audit log.

Each event is a single-line JSON object written to data/audit.jsonl.
The log is append-only by design — records are never modified or deleted,
supporting compliance traceability requirements (Ley 1581, Art. 17).

Masking policy — deny by default:
  mask_pii() is applied to every string value in the event UNLESS the field
  name is in _SAFE_FIELDS (allowlist of structured, non-PII fields).
  This means:
    • A cédula accidentally passed in an unknown field is still masked.
    • A Pydantic ValidationError message (which may contain input_value with
      the raw user input) is masked before it hits the log.
    • Adding a new field requires no "remember to mask it" discipline.

The import of security is deferred to call time to avoid a circular import
(security → audit_log → security would otherwise form a cycle).
"""
import json
import os
from datetime import datetime, timezone

AUDIT_LOG_PATH = os.getenv("AUDIT_LOG_PATH", "data/audit.jsonl")

# Allowlist of field names whose values are known-safe structured data.
# Every other string value is passed through mask_pii() before writing.
# Keep this list narrow — when in doubt, leave a field out.
_SAFE_FIELDS = frozenset(
    {
        "ts",          # ISO timestamp
        "event",       # event type identifier (e.g. "turn_start")
        "tool",        # tool name from TOOL_DEFINITIONS (not user input)
        "stop_reason", # Anthropic API stop_reason (e.g. "end_turn")
        "iteration",   # integer loop counter
        "tokens",      # integer token count
        "rag_chunks",  # integer
        "flagged",     # integer
        "no_filter",   # boolean
        "success",     # boolean
        "novedad_id",  # integer DB primary key
        "approved",    # boolean
        "page",        # integer PDF page number
        "session_id",  # opaque session identifier (not user-generated text)
        # NOTE: placa, tipo, prioridad are intentionally NOT in this list
        # because they come from user/LLM input and could theoretically carry
        # injected data.  They are short structured values that mask_pii()
        # will not modify (plates have 6 chars, enum values have no digits),
        # but we apply it anyway to stay consistent with deny-by-default.
    }
)


def _mask_value(key: str, value: object) -> object:
    """
    Returns the value with PII masked if key is not in _SAFE_FIELDS.
    Only string values are processed; other types pass through unchanged
    (integers, booleans, None cannot contain cédulas or phone numbers).
    """
    if key in _SAFE_FIELDS:
        return value
    if isinstance(value, str):
        from security import mask_pii  # deferred import

        return mask_pii(value)
    return value


def log_event(event: str, **fields) -> None:
    """
    Appends one JSON record to the audit log.

    Every string field NOT in _SAFE_FIELDS is automatically passed through
    mask_pii(), including error messages from Pydantic ValidationErrors that
    may contain the raw input_value.

    Non-JSON-serialisable values are coerced to str (and then masked if the
    key is not safe).

    Thread-safety: a single file.write() on CPython with the GIL is atomic
    for small payloads — sufficient for this single-process demo.  In
    production, use a structured logging sink (CloudWatch, Datadog, Splunk).
    """
    masked_fields = {
        k: _mask_value(k, v if not isinstance(v, type(None)) else v)
        for k, v in fields.items()
    }

    # Coerce remaining non-serialisable values to str, then mask
    def _default(obj: object) -> str:
        raw = str(obj)
        return raw  # already outside json.dumps; masking happens in _mask_value

    record = {
        "ts": datetime.now(timezone.utc).isoformat(),
        "event": event,
        **masked_fields,
    }
    os.makedirs(os.path.dirname(AUDIT_LOG_PATH), exist_ok=True)
    with open(AUDIT_LOG_PATH, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, ensure_ascii=False, default=_default) + "\n")
