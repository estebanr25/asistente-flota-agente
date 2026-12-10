"""
RAG evaluation: 10 Spanish questions with expected document/page.
Runs the hybrid retrieval pipeline and reports hit rate.

Usage:  python eval.py

Requires the index to be built:  python bootstrap.py

A "hit" is defined as: the expected source document appears anywhere in the
top-N retrieved chunks (config.TOP_N_FINAL).  This is a recall-at-N metric,
not precision.  For a demo corpus of 4 documents it is a reasonable signal;
in production, use a held-out labelled dataset with NDCG or MRR.
"""
import sys

EVAL_QUESTIONS = [
    # (question, expected_source_substring, expected_page_or_None)
    (
        "¿Cada cuántos kilómetros debe hacerse el cambio de aceite de un camión?",
        "mantenimiento",
        1,
    ),
    (
        "¿Cuántas horas de conducción continua puede hacer un conductor sin descansar?",
        "conductor",
        2,
    ),
    (
        "¿Qué información obligatoria debe registrarse al crear una novedad en el sistema?",
        "incidente",
        2,
    ),
    (
        "¿Cuáles son los derechos ARCO según la política de protección de datos?",
        "datos",
        2,
    ),
    (
        "¿Cuál es la meta de disponibilidad de flota según los indicadores de gestión?",
        "mantenimiento",
        2,
    ),
    (
        "¿Qué documentos debe presentar un conductor para vincularse a la empresa?",
        "conductor",
        1,
    ),
    (
        "¿Por qué canales se pueden reportar incidentes operativos?",
        "incidente",
        1,
    ),
    (
        "¿Cuánto tiempo tiene la empresa para responder una solicitud ARCO?",
        "datos",
        3,
    ),
    (
        "¿Qué pasos debe seguir el conductor en caso de un accidente de tránsito?",
        "conductor",
        3,
    ),
    (
        "¿Cuáles son los repuestos críticos que el almacén debe mantener en stock?",
        "mantenimiento",
        3,
    ),
]


def run_eval() -> None:
    try:
        from retrieval import hybrid_search
    except Exception as e:
        print(f"ERROR: Could not load retrieval module: {e}")
        print("Make sure you ran `python bootstrap.py` first.")
        sys.exit(1)

    hits = 0
    total = len(EVAL_QUESTIONS)

    print(f"\n{'=' * 70}")
    print("  RAG Eval — Asistente de Flota")
    print(f"{'=' * 70}\n")

    for i, (question, expected_source, expected_page) in enumerate(EVAL_QUESTIONS, 1):
        try:
            results = hybrid_search(question)
        except Exception as e:
            print(f"Q{i:02d}  ERROR: {e}")
            continue

        retrieved_sources = [r["source"] for r in results]
        retrieved_pages = {r["source"]: r["page"] for r in results}

        source_hit = any(expected_source in s for s in retrieved_sources)
        # Page match is informational only (chunks may span across pages)
        page_match_str = ""
        if source_hit and expected_page is not None:
            matching_source = next(s for s in retrieved_sources if expected_source in s)
            page_match_str = f"  page={retrieved_pages.get(matching_source, '?')}"

        status = "✓ HIT " if source_hit else "✗ MISS"
        if source_hit:
            hits += 1

        print(f"Q{i:02d}  {status}  {question[:60]}")
        print(f"       Expected source containing: '{expected_source}'{page_match_str}")
        print(f"       Retrieved: {retrieved_sources}")
        print()

    hit_rate = hits / total * 100
    print(f"{'=' * 70}")
    print(f"  Hit rate: {hits}/{total} = {hit_rate:.0f}%")
    print(f"{'=' * 70}\n")

    if hit_rate < 70:
        print(
            "⚠  Hit rate below 70%.  Possible causes:\n"
            "   • Index not rebuilt after changing PDFs (run bootstrap.py)\n"
            "   • TOP_N_FINAL too small (increase in .env)\n"
            "   • Embedding model not downloaded yet (first run is slow)\n"
        )


if __name__ == "__main__":
    run_eval()
