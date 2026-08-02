# Goal OS API

Goal OS API is a FastAPI backend for goal tracking and AI-assisted planning, built around structured outputs, clean service boundaries, and persistence.

## What it does

- Create goals
- List goals with pagination
- View goal details with analysis state
- Analyze a saved goal with OpenAI
- Update a goal with `PATCH`
- Generate a plan only after a feasible analysis
- Store generated plan history with checkable next-week tasks
- Review weekly progress using plan task completion and optional user context

## API flow

1. `POST /goals`
2. `POST /goals/{goal_id}/analyze`
3. `PATCH /goals/{goal_id}` if the goal changes
4. `POST /goals/{goal_id}/analyze` again
5. `POST /goals/{goal_id}/plan`
6. `PATCH /goals/{goal_id}/plans/{plan_id}/tasks/{task_id}`
7. `POST /goals/{goal_id}/reviews`

## Example

Create a goal:

```json
{
  "goal": "Become AI Integration Engineer",
  "deadline_months": 12,
  "weekly_hours": 8,
  "current_level": "Java Backend Developer"
}
```

### Endpoints

- `GET /health/live`
- `GET /health/ready`
- `POST /goals`
- `GET /goals`
- `GET /goals/{goal_id}`
- `PATCH /goals/{goal_id}`
- `POST /goals/{goal_id}/analyze`
- `POST /goals/{goal_id}/plan`
- `GET /goals/{goal_id}/plans`
- `GET /goals/{goal_id}/plans/{plan_id}`
- `PATCH /goals/{goal_id}/plans/{plan_id}/tasks/{task_id}`
- `POST /goals/{goal_id}/reviews`
- `GET /goals/{goal_id}/reviews`

## Error Responses

Error responses use a stable code and a human-readable message. Available responses are documented in OpenAPI.

```json
{
  "detail": {
    "code": "GOAL_PLAN_NOT_READY",
    "message": "Goal analysis indicates the goal is not feasible"
  }
}
```

## Health checks

- `GET /health/live` verifies that the FastAPI process is running.
- `GET /health/ready` verifies database connectivity with a lightweight query. It returns `503`
  with `DATABASE_UNAVAILABLE` when the database cannot serve requests.

Health checks do not call OpenAI.

## AI rate limiting

`POST /goals/{goal_id}/analyze`, `POST /goals/{goal_id}/plan`, and
`POST /goals/{goal_id}/reviews` share a limit of 10 requests per 60 seconds for each client IP
(defaults, configurable via `AI_RATE_LIMIT_REQUESTS` / `AI_RATE_LIMIT_WINDOW_SECONDS`).
When exceeded, the API returns `429 RATE_LIMIT_EXCEEDED` and a `Retry-After` header.

The in-memory client bucket cache is capped at 10,000 entries by default
(`AI_RATE_LIMIT_MAX_CLIENTS`); when full, it evicts the least recently used client bucket.

The limit is in-memory and applies only to one API process. It is not shared across multiple
instances or workers; a distributed deployment needs shared rate-limit storage and an
authenticated client identity. The API intentionally uses the direct client address rather than
untrusted `X-Forwarded-For` headers.

## Logging

The API emits structured JSON logs to stdout on a dedicated `app` logger, kept separate from third-party library logging (httpx, SQLAlchemy, uvicorn) so nothing uncontrolled leaks into the JSON stream.

Every response carries an `X-Request-Id` header, including on unhandled server errors, so a client-visible ID can always be correlated back to a log line.

Two record types are emitted:

- `http_request` — one per request: `method`, `path` (no query string), `status_code`, `duration_ms`, `request_id`, and `error_type` when the request ended in an unhandled exception.
- `ai_call` — one per OpenAI call (`analyze` / `plan` / `review`): `operation`, `model`, `duration_ms`, `success`, `error_type`.

All records share `timestamp` (UTC), `level`, `event`, and `request_id`.

Never logged: the OpenAI API key, goal text or prompts, OpenAI response content, or exception messages (`str(exc)`) — only the exception type name (e.g. `"OpenAIError"`) is recorded, since exception messages can echo back request content.

```json
{"timestamp": "2026-07-15T15:47:18.594+00:00", "level": "INFO", "event": "http_request", "method": "GET", "path": "/goals/some-id", "status_code": 500, "duration_ms": 1.37, "error_type": "RuntimeError", "request_id": "082a353a9fd04ef394150fec810af72a"}
```

## Tech stack

- FastAPI
- Pydantic v2
- Pydantic Settings
- SQLAlchemy
- SQLite
- PostgreSQL
- Alembic
- Docker Compose
- OpenAI API

## Environment

Required:

- `OPENAI_API_KEY`

Optional:

- `OPENAI_MODEL` - defaults to `gpt-5.5-mini`
- `OPENAI_TIMEOUT_SECONDS` - defaults to `20`
- `DATABASE_URL` - defaults to `sqlite:///./data/goals.db`
- `LOG_LEVEL` - defaults to `INFO`
- `AI_RATE_LIMIT_REQUESTS` - defaults to `10`
- `AI_RATE_LIMIT_WINDOW_SECONDS` - defaults to `60`
- `AI_RATE_LIMIT_MAX_CLIENTS` - defaults to `10000`

## Run locally

```bash
alembic upgrade head
uvicorn app.main:app --reload
```

Alembic creates and updates the database schema.

For a one-time clean baseline migration, delete the disposable local database first:

```bash
rm -f data/goals.db
alembic upgrade head
```

This deletes all local goals, plans, tasks, and reviews. Databases created before Alembic was
added are not preserved because their constraints may differ from the baseline migration.
`alembic stamp head` is appropriate only after independently verifying that an existing schema
fully matches the baseline; that adoption path is not supported here.

Create a revision after a model change, review its generated operations, then apply it:

```bash
alembic revision --autogenerate -m "describe schema change"
alembic upgrade head
```

## Run with Docker (SQLite)

Build the image:

```bash
docker build -t goal-api .
```

Apply migrations to the named volume before starting the API:

```bash
docker run --rm \
  --env-file .env \
  -v goal-api-data:/app/data \
  goal-api alembic upgrade head
```

Run the API with the same named volume:

```bash
docker run --rm --name goal-api \
  -p 8000:8000 \
  --env-file .env \
  -v goal-api-data:/app/data \
  goal-api
```

Verify the container:

```bash
curl http://localhost:8000/health/live
curl http://localhost:8000/health/ready
```

The image runs Uvicorn without auto-reload and does not include `.env` or local SQLite data.
`goal-api-data` persists `/app/data/goals.db` across container restarts.

## Run with Docker Compose (PostgreSQL)

Start PostgreSQL, apply Alembic migrations, then start the API:

```bash
docker compose up --build
```

The `migrate` service must complete successfully before the `api` service starts. Verify the API:

```bash
curl http://localhost:8000/health/live
curl http://localhost:8000/health/ready
```

`postgres-data` is a named volume, so `docker compose down` keeps goals, plans, tasks, and
reviews. Reset the PostgreSQL database only when needed:

```bash
docker compose down -v
```

Compose creates a new PostgreSQL database; it does not import data from `data/goals.db`.

## Tests

```bash
pytest -q
```

## Quality checks

```bash
ruff check app alembic
pytest -q
```

Enable the local git hook:

```bash
git config core.hooksPath .githooks
```

## Project structure

- `app/routers` - HTTP endpoints
- `app/services` - business logic and OpenAI integration
- `app/repositories` - database access
- `app/db` - SQLAlchemy setup and models
- `app/schemas.py` - request/response contracts

## Architecture

```text
Client
  ↓
FastAPI
  ↓
Services
  ↓
Repositories
  ↓
SQLite / PostgreSQL
OpenAI
  ↑
Goal Analysis / Goal Planning
```

## Current Status

Implemented:

- Goal persistence
- Goal analysis
- Goal updates
- Goal planning
- Plan history persistence
- Checkable plan tasks
- Plan task completion
- Weekly reviews
- Centralized settings and OpenAI client
- Typed and documented API error responses
- Structured JSON logging with request correlation IDs
- Test coverage
- Docker runtime image configuration with verified persistent SQLite volume
- Alembic baseline migration for the current SQLite schema
- PostgreSQL Docker Compose stack with an explicit migration service and named volume
- Liveness and database-readiness health checks
- Shared in-memory rate limiting for AI endpoints

## Notes

- `GET /goals` returns a compact list response.
- `GET /goals/{goal_id}` returns goal details plus analysis state and parsed analysis payload.
- `POST /goals/{goal_id}/plan` persists a generated plan and returns its tasks.
- `POST /goals/{goal_id}/plan` returns `409 Conflict` unless the goal has been analyzed and `feasible == true`.
- SQLite data lives outside git in `./data/goals.db`.
