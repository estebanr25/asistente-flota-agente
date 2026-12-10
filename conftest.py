"""
Shared pytest fixtures.

The in-memory SQLite fixture lets every test that needs database access run
without touching the production data/flota.db file and without requiring any
network or API key.
"""
from datetime import date

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session


@pytest.fixture
def db_engine(tmp_path):
    """
    File-based SQLite engine in a temp directory, seeded with minimal data.

    Uses a file (not :memory:) so the read-only engine tests can open it
    via the SQLite URI mode=ro interface.
    """
    db_path = tmp_path / "test_flota.db"
    db_url = f"sqlite:///{db_path}"
    engine = create_engine(db_url, echo=False)

    from models import Base, Driver, Vehicle

    Base.metadata.create_all(engine)

    with Session(engine) as session:
        driver = Driver(
            nombre="Carlos Ruiz",
            cedula="1023456789",
            telefono="3001234567",
            categoria_licencia="C2",
            fecha_vinculacion=date(2020, 1, 15),
            estado="activo",
        )
        session.add(driver)
        session.flush()

        vehicle = Vehicle(
            placa="ABC123",
            marca="Kenworth",
            modelo=2022,
            tipo="camion",
            capacidad_ton=18.0,
            conductor_id=driver.id,
            estado="activo",
        )
        session.add(vehicle)
        session.commit()

    return engine, db_path


@pytest.fixture
def patch_db(db_engine, monkeypatch):
    """
    Redirects config.DATABASE_URL and models.get_engine() to the test DB.
    Import this fixture into any test that calls tools.execute_tool().
    """
    engine, db_path = db_engine
    db_url = f"sqlite:///{db_path}"

    import config
    import models
    import tools

    monkeypatch.setattr(config, "DATABASE_URL", db_url)
    # Patch both models.get_engine (used by _models.get_engine() in tools.py via
    # the module alias) and also the alias object directly for safety.
    mock_engine = lambda: engine  # noqa: E731
    monkeypatch.setattr(models, "get_engine", mock_engine)
    monkeypatch.setattr(tools._models, "get_engine", mock_engine)

    yield engine, db_path
