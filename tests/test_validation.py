"""
Tests for Pydantic input validation in tools.py — no API key, no DB required.
"""
import pytest
from pydantic import ValidationError

# ---------------------------------------------------------------------------
# ConsultarVehiculoInput
# ---------------------------------------------------------------------------


def test_valid_plate_uppercase():
    from tools import ConsultarVehiculoInput

    obj = ConsultarVehiculoInput(placa="ABC123")
    assert obj.placa == "ABC123"


def test_plate_auto_uppercased():
    from tools import ConsultarVehiculoInput

    obj = ConsultarVehiculoInput(placa="abc123")
    assert obj.placa == "ABC123"


def test_plate_strips_whitespace():
    from tools import ConsultarVehiculoInput

    obj = ConsultarVehiculoInput(placa="  ABC123  ")
    assert obj.placa == "ABC123"


def test_plate_too_short_rejected():
    from tools import ConsultarVehiculoInput

    with pytest.raises(ValidationError):
        ConsultarVehiculoInput(placa="AB123")


def test_plate_too_long_rejected():
    from tools import ConsultarVehiculoInput

    with pytest.raises(ValidationError):
        ConsultarVehiculoInput(placa="ABCD1234")


def test_plate_numbers_first_rejected():
    from tools import ConsultarVehiculoInput

    with pytest.raises(ValidationError):
        ConsultarVehiculoInput(placa="123ABC")


def test_plate_all_letters_rejected():
    from tools import ConsultarVehiculoInput

    with pytest.raises(ValidationError):
        ConsultarVehiculoInput(placa="ABCDEF")


def test_plate_free_text_rejected():
    from tools import ConsultarVehiculoInput

    with pytest.raises(ValidationError):
        ConsultarVehiculoInput(placa="el camion grande")


# ---------------------------------------------------------------------------
# CrearNovedadInput
# ---------------------------------------------------------------------------


def test_crear_novedad_valid():
    from tools import CrearNovedadInput

    obj = CrearNovedadInput(
        placa="XYZ999",
        tipo="mecanico",
        descripcion="Falla en el sistema de frenos detectada.",
        prioridad="alta",
    )
    assert obj.placa == "XYZ999"
    assert obj.tipo == "mecanico"
    assert obj.prioridad == "alta"


def test_invalid_tipo_rejected():
    from tools import CrearNovedadInput

    with pytest.raises(ValidationError):
        CrearNovedadInput(
            placa="ABC123",
            tipo="incendio",  # not in enum
            descripcion="Descripcion de prueba larga.",
            prioridad="alta",
        )


def test_invalid_prioridad_rejected():
    from tools import CrearNovedadInput

    with pytest.raises(ValidationError):
        CrearNovedadInput(
            placa="ABC123",
            tipo="otro",
            descripcion="Descripcion de prueba larga.",
            prioridad="urgente",  # not in enum
        )


def test_descripcion_too_short_rejected():
    from tools import CrearNovedadInput

    with pytest.raises(ValidationError):
        CrearNovedadInput(
            placa="ABC123",
            tipo="otro",
            descripcion="corta",  # < 10 chars
            prioridad="baja",
        )


def test_descripcion_too_long_rejected():
    from tools import CrearNovedadInput

    with pytest.raises(ValidationError):
        CrearNovedadInput(
            placa="ABC123",
            tipo="otro",
            descripcion="x" * 501,  # > 500 chars
            prioridad="baja",
        )


def test_descripcion_exact_minimum():
    from tools import CrearNovedadInput

    obj = CrearNovedadInput(
        placa="ABC123",
        tipo="otro",
        descripcion="x" * 10,
        prioridad="baja",
    )
    assert len(obj.descripcion) == 10
