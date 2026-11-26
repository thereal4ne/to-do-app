# QuickNotes

A small Flask and PostgreSQL notes app with self-service accounts and private per-user notes. The UI uses Flask sessions and same-origin API requests.

## Run with Docker Compose

```sh
docker compose up --build
```

Open `http://localhost:8002`. The Compose stack starts PostgreSQL and the web service; the app creates its tables at startup. The host port defaults to `8002` to avoid colliding with other local services. Set `HOST_PORT` to another available port if needed. Set a strong `SECRET_KEY` in your shell for non-local deployments. No `.env` file is included.

## Run locally

Install `requirements.txt`, provide `DATABASE_URL` (or `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`), then initialize and start:

```sh
python -c "from app import init_db; init_db()"
python app.py
```

The server binds to `0.0.0.0` and uses `PORT` (default `8000`). For production, run `gunicorn --bind 0.0.0.0:${PORT:-8000} app:app`.

## Tests

The standard-library unit tests mock database connections and run without PostgreSQL:

```sh
python -m unittest discover -s tests
```
