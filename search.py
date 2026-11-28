import sqlite3
import unicodedata
import re

import Levenshtein

from storage import DB_PATH


def normalize_query(query: str) -> str:
    """Normaliza la consulta para facilitar las búsquedas."""

    query = query.lower()
    query = unicodedata.normalize("NFD", query)

    query = "".join(
        char for char in query
        if unicodedata.category(char) != "Mn"
    )

    query = re.sub(r"\s+", " ", query)

    return query.strip()


def get_indexed_chunks(db_path=DB_PATH):
    """Obtiene los fragmentos de documentos indexados."""

    with sqlite3.connect(db_path) as conn:
        conn.row_factory = sqlite3.Row

        chunks = conn.execute(
            """
            SELECT
                c.id AS chunk_id,
                c.document_id,
                c.raw_text,
                c.normalized_text,
                c.page_number,
                d.source_url,
                d.page_url,
                d.link_text,
                d.local_path
            FROM chunks AS c
            INNER JOIN documents AS d
                ON c.document_id = d.id
            INNER JOIN document_index AS di
                ON d.id = di.document_id
            WHERE di.status = 'indexed'
            """
        ).fetchall()

    return chunks


def calculate_similarity(query: str, text: str) -> float:
    """Calcula la mayor similitud entre la consulta y el texto."""

    if query in text:
        return 1.0

    words = text.split()
    best_score = 0.0

    for start in range(len(words)):
        candidate = ""

        for end in range(start, len(words)):
            candidate = f"{candidate} {words[end]}".strip()

            score = Levenshtein.ratio(query, candidate)

            if score > best_score:
                best_score = score

            if len(candidate) > len(query) * 1.5:
                break

    return best_score


def search_documents(query: str, threshold: float = 0.65):
    """Busca fragmentos similares a la consulta."""

    normalized_query = normalize_query(query)

    if not normalized_query:
        return []

    chunks = get_indexed_chunks()
    results = []

    for chunk in chunks:
        similarity = calculate_similarity(
            normalized_query,
            chunk["normalized_text"]
        )

        coverage = calculate_term_coverage(
            normalized_query,
            chunk["normalized_text"]
        )

        relevance = (similarity * 0.5) + (coverage * 0.5)

        if relevance >= threshold:
            results.append({
                "document_id": chunk["document_id"],
                "title": chunk["link_text"],
                "source_url": chunk["source_url"],
                "page_url": chunk["page_url"],
                "local_path": chunk["local_path"],
                "page_number": chunk["page_number"],
                "context": chunk["raw_text"],
                "similarity": similarity,
                "coverage": coverage,
                "relevance": relevance
            })

    results.sort(
        key=lambda result: result["relevance"],
        reverse=True
    )

    unique_results = []
    seen_pages = set()

    for result in results:
        page_key = (
            result["document_id"],
            result["page_number"]
        )

        if page_key not in seen_pages:
            unique_results.append(result)
            seen_pages.add(page_key)

    return unique_results


def calculate_term_coverage(query: str, text: str) -> float:
    """Calcula la proporción de términos encontrados, incluyendo errores."""

    query_words = query.split()
    text_words = text.split()

    if not query_words or not text_words:
        return 0.0

    matched_words = 0

    for query_word in query_words:
        best_match = max(
            Levenshtein.ratio(query_word, text_word)
            for text_word in text_words
        )

        if best_match >= 0.8:
            matched_words += 1

    return matched_words / len(query_words)