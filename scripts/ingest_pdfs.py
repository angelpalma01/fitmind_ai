"""
Script de ingesta de manuales FitMind a PostgreSQL + pgvector.

Ejecutar UNA SOLA VEZ (o cuando los PDFs cambien):
    python -m scripts.ingest_pdfs

Proceso:
  1. Lee los 5 PDFs de la carpeta data/
  2. Limpia y fragmenta el texto (chunking semántico con overlap)
  3. Genera embeddings con multilingual-e5-base (768 dimensiones)
  4. Inserta todo en la tabla knowledge_chunks de PostgreSQL
"""

import sys
import os
import re
from pathlib import Path

# Asegurar que el root del proyecto esté en el path
sys.path.insert(0, str(Path(__file__).parent.parent))

from pypdf import PdfReader
from langchain_text_splitters import RecursiveCharacterTextSplitter
from sentence_transformers import SentenceTransformer
from src.database import get_sync_conn
from src.config import settings

DATA_DIR = Path(__file__).parent.parent / "data"

PDFS = [
    "FitMind_IA_Manual_1_Nutricion.pdf",
    "FitMind_IA_Manual_2_Entrenamiento.pdf",
    "FitMind_IA_Manual_3_Anatomia.pdf",
    "FitMind_IA_Manual_4_Suplementacion.pdf",
    "FitMind_IA_Manual_5_Metabolismo_Y_Composicion.pdf",
]


def clean_text(text: str) -> str:
    """Elimina surrogates, espacios duplicados y artefactos de PDF."""
    try:
        text = text.encode("utf-16", "surrogatepass").decode("utf-16", "ignore")
    except Exception:
        pass
    text = re.sub(r"[\ud800-\udfff]", "", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def extract_text_from_pdf(path: Path) -> str:
    """Extrae todo el texto de un PDF con pypdf."""
    reader = PdfReader(str(path))
    pages = []
    for page in reader.pages:
        raw = page.extract_text() or ""
        pages.append(clean_text(raw))
    return "\n\n".join(p for p in pages if p)


def ingest() -> None:
    print("🔤 Cargando modelo de embeddings...")
    model = SentenceTransformer(settings.embedding_model)
    print(f"✅ Modelo '{settings.embedding_model}' listo.\n")

    splitter = RecursiveCharacterTextSplitter(
        chunk_size=500,
        chunk_overlap=100,
        separators=["\n\n", "\n", ". ", " ", ""],
    )

    conn = get_sync_conn()
    cursor = conn.cursor()

    # Limpiar chunks anteriores (re-ingesta limpia)
    cursor.execute("DELETE FROM knowledge_chunks")
    print("🗑️  Tabla knowledge_chunks limpiada.\n")

    total_chunks = 0

    for pdf_name in PDFS:
        pdf_path = DATA_DIR / pdf_name
        if not pdf_path.exists():
            print(f"⚠️  No encontrado: {pdf_path}. Saltando...")
            continue

        manual_nombre = pdf_path.stem  # "FitMind_IA_Manual_1_Nutricion"
        print(f"📄 Procesando: {pdf_name}")

        texto = extract_text_from_pdf(pdf_path)
        if not texto:
            print(f"   ⚠️  Sin texto extraíble. Saltando.")
            continue

        chunks = splitter.split_text(texto)
        chunks = [c for c in chunks if len(c.strip()) > 50]  # descartar muy cortos

        print(f"   ✂️  {len(chunks)} chunks generados.")

        # Embeddings en batch (mucho más rápido que uno a uno)
        embeddings = model.encode(
            [f"passage: {c}" for c in chunks],  # prefijo passage para e5
            normalize_embeddings=True,
            show_progress_bar=True,
        )

        for idx, (chunk, emb) in enumerate(zip(chunks, embeddings)):
            cursor.execute(
                """
                INSERT INTO knowledge_chunks
                    (manual_nombre, chunk_index, contenido, embedding)
                VALUES (%s, %s, %s, %s::vector)
                """,
                (manual_nombre, idx, chunk, emb.tolist()),
            )

        total_chunks += len(chunks)
        print(f"   ✅ {len(chunks)} chunks insertados en PostgreSQL.\n")

    conn.commit()
    cursor.close()
    conn.close()

    print(f"🎉 Ingesta completa. Total de chunks en knowledge_chunks: {total_chunks}")


if __name__ == "__main__":
    ingest()
