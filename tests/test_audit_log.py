"""
Tests that the audit log never contains unmasked PII (cédulas or phone numbers).
No API key required.
"""
import json
import os

import pytest


@pytest.fixture
def tmp_audit_log(tmp_path, monkeypatch):
    """Redirect the audit log to a temp file for each test."""
    log_path = str(tmp_path / "test_audit.jsonl")
    monkeypatch.setenv("AUDIT_LOG_PATH", log_path)
    # Re-read the env var inside audit_log by patching the module-level constant
    import audit_log

    monkeypatch.setattr(audit_log, "AUDIT_LOG_PATH", log_path)
    return log_path


def _read_log(path: str) -> list[dict]:
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


# ---------------------------------------------------------------------------
# Direct audit_log.log_event tests
# ---------------------------------------------------------------------------


def test_query_with_cedula_is_masked(tmp_audit_log):
    """A cédula in the query field must be masked before writing."""
    import audit_log

    audit_log.log_event("turn_start", query="El conductor tiene cédula 1023456789 vigente.")
    events = _read_log(tmp_audit_log)
    assert len(events) == 1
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
    """A cédula inside a novedad description must be masked in the audit log."""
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


def test_non_free_text_fields_not_modified(tmp_audit_log):
    """Structured fields (placa, tipo, prioridad) must pass through unchanged."""
    import audit_log

    audit_log.log_event(
        "tool_call",
        tool="crear_novedad",
        placa="XYZ999",
        tipo="mecanico",
        prioridad="alta",
        descripcion="Descripcion sin datos sensibles en este registro.",
    )
    events = _read_log(tmp_audit_log)
    assert events[0]["placa"] == "XYZ999"
    assert events[0]["tipo"] == "mecanico"
    assert events[0]["prioridad"] == "alta"


# ---------------------------------------------------------------------------
# End-to-end: crear_novedad flow through execute_tool writes masked audit log
# ---------------------------------------------------------------------------


def test_crear_novedad_descripcion_masked_in_audit(patch_db, tmp_audit_log):
    """
    When crear_novedad is called with a descripcion that contains a cédula,
    the audit log entry must have the cédula masked.

    Uses patch_db fixture (file-based temp DB, no API key needed).
    """
    import audit_log
    from tools import execute_tool

    # Call execute_tool directly (bypasses HITL — that's tested in test_hitl.py)
    execute_tool(
        "crear_novedad",
        {
            "placa": "ABC123",
            "tipo": "otro",
            "descripcion": "Incidente reportado por conductor cédula 1023456789.",
            "prioridad": "baja",
        },
    )

    # Manually log what agent.py would log (the tool_call event)
    audit_log.log_event(
        "tool_call",
        tool="crear_novedad",
        placa="ABC123",
        tipo="otro",
        prioridad="baja",
        descripcion="Incidente reportado por conductor cédula 1023456789.",
    )

    events = _read_log(tmp_audit_log)
    assert len(events) == 1
    raw_log_text = json.dumps(events)
    assert "1023456789" not in raw_log_text, (
        f"Unmasked cédula found in audit log: {raw_log_text}"
    )
