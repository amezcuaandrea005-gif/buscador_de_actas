# Sistema de Recopilación y Búsqueda de Actas en PDF

Aplicación web y de línea de comandos desarrollada en Python para recopilar actas en formato PDF desde sitios web, extraer e indexar su contenido en SQLite y consultarlas mediante una interfaz web en Flask con búsqueda aproximada (`Levenshtein`).

## Integrantes
- **Paula Amezcua** — Recopilación (`scraper.py`), almacenamiento (`storage.py`) e indexación (`indexer.py`).
- **Angel Grijalva** — Buscador (`search.py`), interfaz web en Flask (`app.py` y `templates/`) y lógica de similitud con `Levenshtein`.

## Descripción del sistema
El sistema sigue un flujo modular dividido en cuatro etapas:
1. **Registro de fuentes:** se leen las URLs configuradas en `data/sources.json` (o agregadas desde la interfaz web) sin modificar el código fuente.
2. **Recopilación (`scraper.py`):** se recorren las fuentes dentro de los límites configurados y con pausas entre peticiones para localizar y descargar archivos PDF válidos.
3. **Extracción e indexación (`indexer.py`):** se extrae el texto página por página con `pypdf`, se normaliza (minúsculas, sin acentos y con espacios compactados), se divide en fragmentos (`chunks`) con traslape para conservar contexto y se guarda en SQLite.
4. **Búsqueda web (`search.py` y `app.py`):** permite consultar los fragmentos indexados desde el navegador, calcular similitud con `Levenshtein`, filtrar por umbral y ordenar los resultados de mayor a menor coincidencia.

## Estructura del proyecto
- `app.py` — Aplicación web en Flask y rutas de la interfaz.
- `search.py` — Lógica de consulta, normalización y cálculo de similitud con `Levenshtein`.
- `scraper.py` — Recorrido web y descarga de documentos PDF.
- `indexer.py` — Extracción de texto con `pypdf`, fragmentación (`chunks`), normalización e indexación incremental.
- `storage.py` — Gestión de la base de datos SQLite, rutas de archivos y hashes `SHA-256`.
- `data/sources.json` — Lista de URLs fuente configuradas.
- `templates/` — Plantillas HTML de la interfaz web.
- `requirements.txt` — Dependencias del proyecto en Python.
- `.gitignore` — Exclusión de archivos locales/generados como el entorno virtual, la base de datos y los PDFs descargados.

## Instalación y ejecución
1. Clonar el repositorio:
   ```bash
   git clone <URL_DEL_REPOSITORIO>
   cd buscador_de_actas
