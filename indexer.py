
import hashlib
import re
import sqlite3
import unicodedata
from pathlib import Path

from pypdf import PdfReader

from storage import DB_PATH, PDF_DIR, init_db


def normalize_text(text: str) -> str:
    """Normaliza el texto para facilitar las búsquedas."""
    text = text.lower()
    text = unicodedata.normalize("NFD", text)
    text = "".join(
        char for char in text
        if unicodedata.category(char) != "Mn"
    )
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def compute_file_sha256(file_path: Path) -> str:
    """Calcula el SHA-256 de un archivo PDF."""
    sha256 = hashlib.sha256()

    with file_path.open("rb") as file:
        for block in iter(lambda: file.read(65536), b""):
            sha256.update(block)

    return sha256.hexdigest()


def extract_pdf_text(file_path: Path) -> list[tuple[int, str]]:
    """Extrae el texto de un PDF y conserva el número de página."""
    extracted_pages = []

    reader = PdfReader(str(file_path))

    for page_number, page in enumerate(reader.pages, start=1):
        text = page.extract_text()

        if text and text.strip():
            extracted_pages.append((page_number, text.strip()))

    return extracted_pages


def create_chunks(
    extracted_pages: list[tuple[int, str]],
    chunk_size: int = 700,
    overlap: int = 100,
) -> list[tuple[int, int, str]]:
    """Divide el texto de las páginas en fragmentos."""
    chunks = []

    if chunk_size <= 0 or overlap < 0 or overlap >= chunk_size:
        raise ValueError("Los parámetros de fragmentación no son válidos.")

    for page_number, text in extracted_pages:
        start = 0
        chunk_index = 0

        while start < len(text):
            end = start + chunk_size
            chunk_text = text[start:end].strip()

            if chunk_text:
                chunks.append(
                    (page_number, chunk_index, chunk_text)
                )

            start += chunk_size - overlap
            chunk_index += 1

    return chunks


def save_document_chunks(
    document_id: int,
    file_hash: str,
    chunks: list[tuple[int, int, str]],
    db_path: Path = DB_PATH,
) -> None:
    """Guarda los fragmentos y registra el estado de indexación."""

    with sqlite3.connect(db_path) as conn:
        conn.execute(
            "DELETE FROM chunks WHERE document_id = ?",
            (document_id,),
        )

        for page_number, chunk_index, raw_text in chunks:
            normalized_text = normalize_text(raw_text)

            conn.execute(
                """
                INSERT INTO chunks (
                    document_id,
                    chunk_index,
                    raw_text,
                    normalized_text,
                    page_number
                )
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    document_id,
                    chunk_index,
                    raw_text,
                    normalized_text,
                    page_number,
                ),
            )

        conn.execute(
            """
            INSERT INTO document_index (
                document_id,
                indexed_sha256,
                status,
                error_message,
                indexed_at
            )
            VALUES (?, ?, 'indexed', NULL, CURRENT_TIMESTAMP)
            ON CONFLICT(document_id) DO UPDATE SET
                indexed_sha256 = excluded.indexed_sha256,
                status = 'indexed',
                error_message = NULL,
                indexed_at = CURRENT_TIMESTAMP
            """,
            (document_id, file_hash),
        )

        conn.commit()


def save_index_error(
    document_id: int,
    file_hash: str | None,
    error_message: str,
    status: str = "error",
    db_path: Path = DB_PATH,
) -> None:
    """Registra un error durante la indexación de un documento."""

    with sqlite3.connect(db_path) as conn:
        conn.execute(
            """
            DELETE FROM chunks
            WHERE document_id = ?
            """,
            (document_id,),
        )

        conn.execute(
            """
            INSERT INTO document_index (
                document_id,
                indexed_sha256,
                status,
                error_message,
                indexed_at
            )
            VALUES (?, ?, ?, ?, CURRENT_TIMESTAMP)
            ON CONFLICT(document_id) DO UPDATE SET
                indexed_sha256 = excluded.indexed_sha256,
                status = 'error',
                error_message = excluded.error_message,
                indexed_at = CURRENT_TIMESTAMP
            """,
            (document_id, file_hash, status, error_message),
        )

        conn.commit()


def get_documents_to_index(
    db_path: Path = DB_PATH,
) -> list[sqlite3.Row]:
    """Obtiene los documentos descargados que necesitan indexarse."""

    with sqlite3.connect(db_path) as conn:
        conn.row_factory = sqlite3.Row

        documents = conn.execute(
            """
            SELECT
                d.id,
                d.source_url,
                d.page_url,
                d.link_text,
                d.local_path,
                d.sha256,
                di.indexed_sha256,
                di.status AS index_status
            FROM documents AS d
            LEFT JOIN document_index AS di
                ON d.id = di.document_id
            WHERE d.status = 'downloaded'
            """
        ).fetchall()

    pending_documents = []

    for document in documents:
        if not document["local_path"]:
            pending_documents.append(document)
            continue

        file_path = Path(document["local_path"])

        if not file_path.is_absolute():
            file_path = PDF_DIR / file_path

        if not file_path.is_file():
            pending_documents.append(document)
            continue

        current_hash = compute_file_sha256(file_path)

        if current_hash != document["indexed_sha256"]:
            pending_documents.append(document)

    return pending_documents


def index_document(document: sqlite3.Row) -> str:
    """Extrae, divide e indexa el contenido de un documento."""

    document_id = document["id"]
    file_path = Path(document["local_path"])

    if not file_path.is_absolute():
        file_path = PDF_DIR / file_path

    if not file_path.is_file():
        error_message = f"No se encontró el archivo: {file_path}"
        save_index_error(document_id, None, error_message)
        return "error"

    try:
        file_hash = compute_file_sha256(file_path)

        extracted_pages = extract_pdf_text(file_path)

        if not extracted_pages:
            save_index_error(
                document_id,
                file_hash,
                "El PDF no contiene texto extraíble.",
                status="no_text",
            )
            return "no_text"

        chunks = create_chunks(extracted_pages)

        if not chunks:
            save_index_error(
                document_id,
                file_hash,
                "No se pudieron generar fragmentos de texto.",
                status="no_text",
            )
            return "no_text"

        save_document_chunks(document_id, file_hash, chunks)

        return "indexed"

    except Exception as error:
        save_index_error(
            document_id,
            file_hash if "file_hash" in locals() else None,
            str(error),
        )
        return "error"


def index_documents() -> dict[str, int]:
    """Indexa todos los documentos pendientes y devuelve un resumen."""

    init_db()

    documents = get_documents_to_index()

    results = {
        "total": len(documents),
        "indexed": 0,
        "no_text": 0,
        "error": 0,
    }

    for document in documents:
        status = index_document(document)
        results[status] += 1

        print(
            f"Documento {document['id']}: "
            f"{document['link_text']} -> {status}"
        )

    return results


if __name__ == "__main__":
    results = index_documents()

    print("\nResumen de indexación:")
    print(f"Total procesados: {results['total']}")
    print(f"Indexados correctamente: {results['indexed']}")
    print(f"Sin texto extraíble: {results['no_text']}")
    print(f"Con errores: {results['error']}")