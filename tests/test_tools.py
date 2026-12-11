"""
Tests for tool executors — no API key required.
Uses the patch_db fixture from conftest.py (file-based temp SQLite).
"""
import sqlite3

import pytest
from sqlalchemy import create_engine, text

# ---------------------------------------------------------------------------
# R22 / R23 — Read-only engine rejects writes
# ---------------------------------------------------------------------------


def test_readonly_engine_rejects_insert(tmp_path):
    """
    Proves that the SQLite mode=ro flag causes the SQLite library to refuse
    INSERT statements.  This is enforced by the SQLite library (not the OS)
    — the library opens the file read-only and rejects writes in its own code.
    """
    db_path = tmp_path / "ro_test.db"

    # Build a valid DB first with write access
    write_engine = create_engine(f"sqlite:///{db_path}", echo=False)
    with write_engine.connect() as conn:
        conn.execute(text("CREATE TABLE dummy (id INTEGER PRIMARY KEY)"))
        conn.commit()
    write_engine.dispose()

    # Now open read-only via the same creator logic as tools.get_readonly_engine()
    def _ro_creator():
        return sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)

    ro_engine = create_engine("sqlite://", creator=_ro_creator, echo=False)

    with ro_engine.connect() as conn:
        with pytest.raises(Exception, match="attempt to write a readonly database"):
            conn.execute(text("INSERT INTO dummy VALUES (99)"))
            conn.commit()


def test_readonly_engine_allows_select(tmp_path):
    """Read-only engine must still allow SELECT queries."""
    db_path = tmp_path / "ro_select.db"

    write_engine = create_engine(f"sqlite:///{db_path}", echo=False)
    with write_engine.connect() as conn:
        conn.execute(text("CREATE TABLE dummy (id INTEGER PRIMARY KEY)"))
        conn.execute(text("INSERT INTO dummy VALUES (1)"))
        conn.commit()
    write_engine.dispose()

    def _ro_creator():
        return sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)

    ro_engine = create_engine("sqlite://", creator=_ro_creator, echo=False)

    with ro_engine.connect() as conn:
        rows = conn.execute(text("SELECT id FROM dummy")).fetchall()
    assert rows == [(1,)]


# ---------------------------------------------------------------------------
# consultar_vehiculo — queries against the patched test DB
# ---------------------------------------------------------------------------


def test_consultar_vehiculo_found(patch_db, monkeypatch):
    """consultar_vehiculo returns the seeded vehicle data."""
    _engine, db_path = patch_db

    # Redirect get_readonly_engine() to the test DB
    import tools

    def _mock_ro():
        def _creator():
            return sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)

        return create_engine("sqlite://", creator=_creator, echo=False)

    monkeypatch.setattr(tools, "get_readonly_engine", _mock_ro)

    result = tools.execute_tool("consultar_vehiculo", {"placa": "ABC123"})
    assert "error" not in result
    assert result["placa"] == "ABC123"
    assert result["marca"] == "Kenworth"


def test_consultar_vehiculo_masks_pii(patch_db, monkeypatch):
    """Cédula and phone must be masked in the returned data."""
    _engine, db_path = patch_db

    import tools

    def _mock_ro():
        def _creator():
            return sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)

        return create_engine("sqlite://", creator=_creator, echo=False)

    monkeypatch.setattr(tools, "get_readonly_engine", _mock_ro)

    result = tools.execute_tool("consultar_vehiculo", {"placa": "ABC123"})
    conductor = result.get("conductor") or {}
    # Raw PII values must not appear
    assert "1023456789" not in str(conductor)
    assert "3001234567" not in str(conductor)


def test_consultar_vehiculo_not_found(patch_db, monkeypatch):
    _engine, db_path = patch_db

    import tools

    def _mock_ro():
        def _creator():
            return sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)

        return create_engine("sqlite://", creator=_creator, echo=False)

    monkeypatch.setattr(tools, "get_readonly_engine", _mock_ro)

    result = tools.execute_tool("consultar_vehiculo", {"placa": "ZZZ999"})
    assert "error" in result


# ---------------------------------------------------------------------------
# crear_novedad — against patched test DB
# ---------------------------------------------------------------------------


def test_crear_novedad_inserts_record(patch_db):
    """crear_novedad should insert a row and return the new id."""
    from sqlalchemy.orm import Session

    from models import Incident
    from tools import execute_tool

    engine, _db_path = patch_db

    result = execute_tool(
        "crear_novedad",
        {
            "placa": "ABC123",
            "tipo": "mecanico",
            "descripcion": "Falla detectada en sistema de frenos.",
            "prioridad": "alta",
        },
    )
    assert result.get("success") is True
    assert "novedad_id" in result
    assert result["creado_por"] == "agente"

    # Verify the row is actually in the DB
    with Session(engine) as session:
        incident = session.get(Incident, result["novedad_id"])
        assert incident is not None
        assert incident.placa == "ABC123"
        assert incident.creado_por == "agente"


def test_crear_novedad_nonexistent_vehicle(patch_db):
    """crear_novedad for unknown plate returns an error dict, no DB write."""
    from sqlalchemy.orm import Session

    from models import Incident
    from tools import execute_tool

    engine, _db_path = patch_db

    result = execute_tool(
        "crear_novedad",
        {
            "placa": "ZZZ999",
            "tipo": "otro",
            "descripcion": "Descripcion de prueba para placa inexistente.",
            "prioridad": "baja",
        },
    )
    assert "error" in result

    with Session(engine) as session:
        count = session.query(Incident).count()
    assert count == 0


def test_crear_novedad_invalid_input_no_db_access(patch_db):
    """Pydantic validation failure must not reach the DB."""
    from sqlalchemy.orm import Session

    from models import Incident
    from tools import execute_tool

    engine, _db_path = patch_db

    result = execute_tool(
        "crear_novedad",
        {
            "placa": "INVALID",
            "tipo": "mecanico",
            "descripcion": "Descripcion.",
            "prioridad": "alta",
        },
    )
    assert "error" in result

    with Session(engine) as session:
        count = session.query(Incident).count()
    assert count == 0
