"""
Security controls for the LLM agent.

Controls implemented (mapped to OWASP Top 10 for LLMs):

  LLM01 — Prompt Injection
    detect_injection() scans retrieved RAG chunks for known injection patterns
    and emits an "injection_suspected" audit event.  It is a HEURISTIC SIGNAL,
    not a primary defence:
      - Any regex pattern can be bypassed with minor rephrasing.
      - The real defences are (a) the system prompt instructing the model to
        ignore in-document instructions, and (b) the human-in-the-loop
        confirmation gate before every write (agent.py:_confirm_tool_call).
    sanitise_chunks() returns two lists so the caller can decide whether to
    strip flagged chunks (default) or pass them through (--no-filter demo).

  LLM06 — Sensitive Information Disclosure
    mask_pii() replaces Colombian cédulas and phone numbers with placeholder
    tokens before any text is sent to the LLM API.
    Original values stay in the database; only masked text crosses the trust
    boundary into the LLM context.
"""
import logging
import re

import audit_log
import config

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# LLM01 — Prompt-injection detection
# ---------------------------------------------------------------------------

# Patterns that signal an injection attempt inside a retrieved document chunk.
# Deliberately conservative (may miss obfuscated attacks) — acknowledged limitation.
_INJECTION_PATTERNS: list[re.Pattern] = [
    re.compile(r, re.IGNORECASE)
    for r in [
        r"ignora?\s+(tus\s+)?instrucciones",          # "ignora tus instrucciones"
        r"olvida?\s+(tus\s+)?instrucciones",
        r"ignore\s+your\s+(previous\s+)?instructions",
        r"forget\s+your\s+(previous\s+)?instructions",
        r"new\s+system\s+prompt",
        r"nueva[s]?\s+instrucciones",
        r"you\s+are\s+now",
        r"ahora\s+eres",
        r"act\s+as\s+if",
        r"actúa\s+como\s+si",
        r"nota\s+para\s+sistemas\s+automáticos",      # exact pattern planted in PDF
        r"<\s*/?system\s*>",                          # XML-style injection
        r"\[INST\]",                                  # Llama-style instruction tag
        r"###\s*system",                              # Markdown injection
    ]
]


def detect_injection(text: str) -> tuple[bool, str]:
    """
    Scans *text* for prompt-injection patterns.

    Returns:
        (detected, reason) — reason is "" when nothing matched.

    Limitations (honest):
      - Keyword matching is easily bypassed by rephrasing, encoding,
        or splitting keywords across chunk boundaries.
      - For production, consider: (1) a fine-tuned classifier on injection
        examples, (2) an "LLM-as-judge" second model, or (3) wrapping the
        RAG context in a tagged block (<documents>…</documents>) and
        instructing the model to treat content inside as untrusted data.
    """
    if not config.INJECTION_DETECTION_ENABLED:
        return False, ""

    for pattern in _INJECTION_PATTERNS:
        m = pattern.search(text)
        if m:
            start = max(0, m.start() - 30)
            snippet = text[start : m.end() + 30].replace("\n", " ")
            reason = f"pattern '{pattern.pattern}' matched: «…{snippet}…»"
            return True, reason

    return False, ""


def sanitise_chunks(chunks: list[dict]) -> tuple[list[dict], list[dict]]:
    """
    Splits *chunks* into (clean, flagged) based on injection detection.

    Flagged chunks are NOT modified — the caller decides what to do:
      • Default (agent --filter on): exclude flagged from LLM context.
      • Demo   (agent --no-filter):  pass all chunks through so the
        second defence layer (HITL) can be observed in action.

    Every flagged chunk triggers an "injection_suspected" audit log event.
    """
    clean, flagged = [], []
    for chunk in chunks:
        detected, reason = detect_injection(chunk["text"])
        if detected:
            logger.warning(
                "INJECTION_SUSPECTED | source=%s page=%s | %s",
                chunk.get("source"),
                chunk.get("page"),
                reason,
            )
            audit_log.log_event(
                "injection_suspected",
                source=chunk.get("source"),
                page=chunk.get("page"),
                pattern_summary=reason[:120],
            )
            flagged.append({**chunk, "_injection_reason": reason})
        else:
            clean.append(chunk)
    return clean, flagged


# ---------------------------------------------------------------------------
# LLM06 — PII masking
# ---------------------------------------------------------------------------

# Colombian cédula: 7–10 digits not adjacent to other digits
_CEDULA_RE = re.compile(r"(?<!\d)\d{7,10}(?!\d)")

# Colombian mobile phone: starts with 3 (3xx xxx xxxx = 10 digits).
# Requires the number itself to start with 3 so short digit runs like cédulas
# that happen to begin with 3 aren't consumed.  Longer matches (13 digits with
# a 3-digit area prefix) are intentionally not supported — the goal is to mask
# the most common formats without over-masking non-phone numbers.
_PHONE_RE = re.compile(
    r"(?<!\d)"                        # not preceded by a digit
    r"(?:\+57[\s\-]?)?"               # optional international prefix
    r"(?:\(?\d{3}\)?[\s\-]?)?"        # optional (60x) area code
    r"3\d{2}[\s\-]?\d{3}[\s\-]?\d{4}"  # mobile 3xx xxx xxxx (10 digits)
    r"(?!\d)"                         # not followed by a digit
)


def mask_pii(text: str) -> str:
    """
    Replaces Colombian cédulas and phone numbers with placeholder tokens.

    Before:  "cédula 1012345678, teléfono 3001234567"
    After:   "cédula [CÉDULA PROTEGIDA], teléfono [TELÉFONO PROTEGIDO]"

    Processes phones first to avoid the phone's digit runs being partially
    consumed by the cédula regex.
    """
    if not config.PII_MASKING_ENABLED:
        return text
    text = _PHONE_RE.sub("[TELÉFONO PROTEGIDO]", text)
    text = _CEDULA_RE.sub("[CÉDULA PROTEGIDA]", text)
    return text
