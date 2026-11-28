
import Levenshtein

from flask import Flask, render_template, request
from markupsafe import Markup, escape

from search import normalize_query, search_documents
from storage import add_source, get_active_sources
from scraper import scrape_sources
from indexer import index_documents

app = Flask(__name__)

RESULTS_PER_PAGE = 10


def highlight_context(text, query):
    """Resalta las palabras de la consulta y sus coincidencias aproximadas."""

    query_words = [
        word
        for word in normalize_query(query).split()
        if len(word) >= 3
    ]

    parts = []
    last_position = 0

    for match in __import__("re").finditer(r"\w+", text):
        word = match.group()
        normalized_word = normalize_query(word)

        is_match = any(
            Levenshtein.ratio(query_word, normalized_word) >= 0.8
            for query_word in query_words
        )

        if is_match:
            parts.append(escape(text[last_position:match.start()]))
            parts.append(
                Markup("<mark>") + escape(word) + Markup("</mark>")
            )
            last_position = match.end()

    parts.append(escape(text[last_position:]))

    return Markup("").join(parts)


@app.route("/", methods=["GET", "POST"])
def index():
    query = ""
    results = []
    searched = False
    page = 1
    total_results = 0
    total_pages = 0

    if request.method == "POST":
        query = request.form.get("query", "").strip()
        searched = True

    elif request.method == "GET":
        query = request.args.get("query", "").strip()
        searched = bool(query)

    try:
        page = int(request.values.get("page", 1))
        page = max(page, 1)
    except ValueError:
        page = 1

    if query:
        all_results = search_documents(query)

        total_results = len(all_results)
        total_pages = (
            (total_results + RESULTS_PER_PAGE - 1)
            // RESULTS_PER_PAGE
        )

        if total_pages > 0:
            page = min(page, total_pages)

            start = (page - 1) * RESULTS_PER_PAGE
            end = start + RESULTS_PER_PAGE

            results = all_results[start:end]

            for result in results:
                result["highlighted_context"] = highlight_context(
                    result["context"],
                    query
                )
    sources = get_active_sources()

    return render_template(
        "index.html",
        query=query,
        results=results,
        searched=searched,
        page=page,
        total_pages=total_pages,
        total_results=total_results,
        sources=sources
    )


@app.route("/agregar-fuente", methods=["POST"])
def agregar_fuente():
    url = request.form.get("url", "").strip()

    if not url:
        mensaje = "Debe ingresar una URL."
        tipo_mensaje = "warning"

    elif not url.startswith(("http://", "https://")):
        mensaje = "La URL debe comenzar con http:// o https://."
        tipo_mensaje = "danger"

    else:
        try:
            agregada = add_source(url)

            if agregada:
                mensaje = "La fuente se registró correctamente."
                tipo_mensaje = "success"
            else:
                mensaje = "Esta URL ya se encuentra registrada."
                tipo_mensaje = "warning"

        except Exception:
            mensaje = "Ocurrió un error al registrar la fuente."
            tipo_mensaje = "danger"

    query = request.form.get("query", "").strip()
    results = search_documents(query) if query else []

    for result in results:
        result["highlighted_context"] = highlight_context(
            result["context"],
            query
        )
    sources = get_active_sources()

    return render_template(
        "index.html",
        query=query,
        results=results,
        searched=bool(query),
        page=1,
        total_pages=(
            (len(results) + RESULTS_PER_PAGE - 1)
            // RESULTS_PER_PAGE
        ),
        total_results=len(results),
        mensaje=mensaje,
        tipo_mensaje=tipo_mensaje,
        sources=sources
    )


@app.route("/ejecutar-scraping", methods=["POST"])
def ejecutar_scraping():
    try:
        stats = scrape_sources()

        mensaje = "El proceso de recopilación finalizó correctamente."
        tipo_mensaje = "success"

    except Exception as exc:
        stats = None
        mensaje = f"Ocurrió un error durante la recopilación: {exc}"
        tipo_mensaje = "danger"

    sources = get_active_sources()

    return render_template(
        "index.html",
        query="",
        results=[],
        searched=False,
        page=1,
        total_pages=0,
        total_results=0,
        sources=sources,
        mensaje=mensaje,
        tipo_mensaje=tipo_mensaje,
        scraping_stats=stats
    )


@app.route("/ejecutar-indexacion", methods=["POST"])
def ejecutar_indexacion():
    try:
        stats = index_documents()
        mensaje = "El proceso de indexación finalizó correctamente."
        tipo_mensaje = "success"
    except Exception as exc:
        stats = None
        mensaje = f"Ocurrió un error durante la indexación: {exc}"
        tipo_mensaje = "danger"

    sources = get_active_sources()

    return render_template(
        "index.html",
        query="",
        results=[],
        searched=False,
        page=1,
        total_pages=0,
        total_results=0,
        sources=sources,
        mensaje=mensaje,
        tipo_mensaje=tipo_mensaje,
        indexing_stats=stats
    )


if __name__ == "__main__":
    app.run(debug=True)
