"""
One-time setup:  python bootstrap.py

Runs the three pipeline steps in order:
  1. generate_docs.py  — creates 4 fictional PDFs in data/docs/
  2. seed_db.py        — creates and seeds data/flota.db
  3. ingest.py         — builds the RAG index in data/index/

After this runs, start the agent with:  python agent.py
"""
import subprocess
import sys


def run(script: str) -> None:
    print(f"\n{'=' * 60}")
    print(f"  {script}")
    print("=" * 60)
    subprocess.run([sys.executable, script], check=True)


if __name__ == "__main__":
    run("generate_docs.py")
    run("seed_db.py")
    run("ingest.py")
    print("\n✓ Bootstrap completo. Ejecuta:  python agent.py")
