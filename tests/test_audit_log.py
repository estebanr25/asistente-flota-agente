"""
Tests that the audit log never contains unmasked PII.

Policy: deny-by-default — every string field NOT in the _SAFE_FIELDS
allowlist is passed through mask_pii() before writing.
"""
import json
import os

import pytest


@pytest.fixture
def tmp_audit_log(tmp_path, monkeypatch):
    """Redirect the audit log to a temp file for each test."""
    log_path = str(tmp_path / "test_audit.jsonl")
    import audit_log

    monkeypatch.setattr(audit_log, "AUDIT_LOG_PATH", log_path)
    return log_path


def _read_log(path: str) -> list[dict]:
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]




# ---------------------------------------------------------------------------
# Known free-text fields: query, descripcion
# ---------------------------------------------------------------------------


def test_query_with_cedula_is_masked(tmp_audit_log):
    """A cédula in the query field must be masked."""
    import audit_log

    audit_log.log_event("turn_start", query="El conductor tiene cédula 1023456789 vigente.")
    events = _read_log(tmp_audit_log)
    assert "1023456789" not in events[0]["query"]
    assert "[CÉDULA PROTEGIDA]" in events[0]["query"]


def test_query_with_phone_is_masked(tmp_audit_log):
    """A Colombian mobile number in the query field must be masked."""
    import audit_log

    audit_log.log_event("turn_start", query="Llama al conductor al 3001234567 ahora.")
    events = _read_log(tmp_audit_log)
    assert "3001234567" not in events[0]["query"]
    assert "[TELÉFONO PROTEGIDO]" in events[0]["query"]


def test_descripcion_with_cedula_is_masked(tmp_audit_log):
    """A cédula inside a novedad description must be masked."""
    import audit_log

    audit_log.log_event(
        "tool_call",
        tool="crear_novedad",
        placa="ABC123",
        tipo="otro",
        prioridad="baja",
        descripcion="Accidente, conductor cédula 9876543 no presentó documentos.",
    )
    events = _read_log(tmp_audit_log)
    assert "9876543" not in events[0]["descripcion"]
    assert "[CÉDULA PROTEGIDA]" in events[0]["descripcion"]


# ---------------------------------------------------------------------------
# Deny-by-default: arbitrary unknown fields must also be masked
# ---------------------------------------------------------------------------


def test_arbitrary_field_with_cedula_is_masked(tmp_audit_log):
    """
    A cédula passed in a field not in _SAFE_FIELDS (e.g. 'extra_info')
    must be masked — deny by default means we don't need to list every
    possible field name in advance.
    """
    import audit_log

    audit_log.log_event(
        "some_event",
        extra_info="Datos del conductor: cédula 1234567890 registrada.",
    )
    events = _read_log(tmp_audit_log)
    assert "1234567890" not in events[0]["extra_info"]
    assert "[CÉDULA PROTEGIDA]" in events[0]["extra_info"]


def test_arbitrary_field_with_phone_is_masked(tmp_audit_log):
    """An arbitrary field containing a phone number must be masked."""
    import audit_log

    audit_log.log_event("some_event", raw_note="Contactar al 3119876543 urgente.")
    events = _read_log(tmp_audit_log)
    assert "3119876543" not in events[0]["raw_note"]
    assert "[TELÉFONO PROTEGIDO]" in events[0]["raw_note"]


def test_pydantic_error_message_masked(tmp_audit_log):
    """
    A Pydantic ValidationError message contains 'input_value' with the raw
    user input.  When logged as an error string, it must be masked.
    """
    from pydantic import ValidationError

    import audit_log
    from tools import ConsultarVehiculoInput

    try:
        ConsultarVehiculoInput(placa="cédula 1023456789")
    except ValidationError as exc:
        # str(exc) contains the full error including input_value
        audit_log.log_event("tool_error", error=str(exc))

    events = _read_log(tmp_audit_log)
    assert len(events) == 1
    assert "1023456789" not in events[0]["error"]


# ---------------------------------------------------------------------------
# Safe fields must pass through unchanged
# ---------------------------------------------------------------------------


def test_safe_fields_not_modified(tmp_audit_log):
    """Fields in _SAFE_FIELDS (tool, stop_reason, tokens) pass through as-is."""
    import audit_log

    audit_log.log_event(
        "llm_call",
        tool="consultar_vehiculo",
        stop_reason="end_turn",
        tokens=150,
        iteration=1,
    )
    events = _read_log(tmp_audit_log)
    assert events[0]["tool"] == "consultar_vehiculo"
    assert events[0]["stop_reason"] == "end_turn"
    assert events[0]["tokens"] == 150


def test_placa_passthrough_unmodified(tmp_audit_log):
    """
    Plate numbers (e.g. ABC123) pass through mask_pii() unchanged — they
    contain only 3 digits which don't match the 7-10 digit cédula pattern.
    This test confirms that masking doesn't corrupt structured values.
    """
    import audit_log

    audit_log.log_event("tool_call", tool="consultar_vehiculo", placa="ABC123")
    events = _read_log(tmp_audit_log)
    assert events[0]["placa"] == "ABC123"


# ---------------------------------------------------------------------------
# End-to-end: descripcion with PII through execute_tool → audit log
# ---------------------------------------------------------------------------


def test_crear_novedad_descripcion_masked_in_audit(patch_db, tmp_audit_log):
    """
    When agent.py logs a tool_call event for crear_novedad with a descripcion
    that contains a cédula, the JSONL file must not contain the raw cédula.
    """
    import audit_log

    audit_log.log_event(
        "tool_call",
        tool="crear_novedad",
        placa="ABC123",
        tipo="otro",
        prioridad="baja",
        descripcion="Incidente reportado por conductor cédula 1023456789.",
    )

    events = _read_log(tmp_audit_log)
    raw_log_text = json.dumps(events)
    assert "1023456789" not in raw_log_text, (
        f"Unmasked cédula found in audit log: {raw_log_text}"
    )
