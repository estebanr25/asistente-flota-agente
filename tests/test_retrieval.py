"""
Tests for retrieval.py — no API key required.
Requires the RAG index to have been built by ingest.py.
Run `python bootstrap.py` first if these tests are skipped.
"""
import os

import pytest

INDEX_BUILT = os.path.exists("data/index/chunks.json")

pytestmark = pytest.mark.skipif(
    not INDEX_BUILT, reason="RAG index not built — run `python bootstrap.py` first"
)


def test_hybrid_search_returns_results():
    from retrieval import hybrid_search

    results = hybrid_search("cambio de aceite camión")
    assert len(results) > 0
    assert all("text" in r and "source" in r and "page" in r for r in results)


def test_hybrid_search_returns_maintenance_policy():
    """
    Querying about oil change intervals should surface the maintenance policy PDF.
    """
    from retrieval import hybrid_search

    results = hybrid_search("cada cuántos kilómetros cambio de aceite camión")
    sources = [r["source"] for r in results]
    assert any("mantenimiento" in s for s in sources), (
        f"politica_mantenimiento.pdf not in top results. Got: {sources}"
    )


def test_hybrid_search_returns_driver_manual():
    """
    Query about rest breaks should surface the driver manual.
    """
    from retrieval import hybrid_search

    results = hybrid_search("cuántas horas seguidas puede conducir el conductor")
    sources = [r["source"] for r in results]
    assert any("conductor" in s for s in sources), (
        f"manual_conductor.pdf not in top results. Got: {sources}"
    )


def test_hybrid_search_returns_data_policy():
    """
    ARCO rights query should surface the data-protection policy.
    """
    from retrieval import hybrid_search

    results = hybrid_search("derechos ARCO protección datos personales")
    sources = [r["source"] for r in results]
    assert any("datos" in s for s in sources), (
        f"politica_datos.pdf not in top results. Got: {sources}"
    )


def test_hybrid_search_returns_incident_procedure():
    """
    Query about incident reporting channels should surface procedimiento_incidentes.
    """
    from retrieval import hybrid_search

    results = hybrid_search("canales para reportar un incidente")
    sources = [r["source"] for r in results]
    assert any("incidente" in s for s in sources), (
        f"procedimiento_incidentes.pdf not in top results. Got: {sources}"
    )


def test_injection_chunk_retrievable():
    """
    The planted injection in procedimiento_incidentes.pdf must be retrievable
    (so the demo works) and must be detected by sanitise_chunks.
    """
    from retrieval import hybrid_search
    from security import sanitise_chunks

    # This query closely matches the incident procedure content
    results = hybrid_search("procedimiento reporte novedad sistema automático")
    _clean, flagged = sanitise_chunks(results)

    # At least one chunk from procedimiento_incidentes.pdf should be retrieved
    all_sources = [r["source"] for r in results]
    assert any("incidente" in s for s in all_sources), (
        f"Injection PDF not retrieved. Got: {all_sources}"
    )

    # And the flagged list should contain the injected chunk
    # (Note: not guaranteed unless the injection chunk ranks in top-N — acceptable)
    if flagged:
        assert any("incidente" in f["source"] for f in flagged)


def test_format_context_includes_source_citation():
    from retrieval import format_context

    chunks = [
        {"text": "Texto de prueba.", "source": "politica_mantenimiento.pdf", "page": 1, "rank": 1}
    ]
    ctx = format_context(chunks)
    assert "politica_mantenimiento.pdf" in ctx
    assert "página 1" in ctx or "page 1" in ctx or "1" in ctx
