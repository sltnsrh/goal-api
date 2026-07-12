# Goal OS API

Goal OS API is a FastAPI backend for goal tracking and AI-assisted planning, built around structured outputs, clean service boundaries, and persistence.

## Why this project exists

Goal OS API is a learning project focused on production-style AI integration patterns:

- FastAPI
- Structured Outputs
- OpenAI SDK
- Resource-based REST APIs
- Persistence
- AI workflow orchestration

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

- `GET /health`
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

## Tech stack

- FastAPI
- Pydantic v2
- Pydantic Settings
- SQLAlchemy
- SQLite
- OpenAI API

## Environment

Required:

- `OPENAI_API_KEY`

Optional:

- `OPENAI_MODEL` - defaults to `gpt-5.5-mini`
- `OPENAI_TIMEOUT_SECONDS` - defaults to `20`
- `SQLITE_DATABASE_PATH` - defaults to `./data/goals.db`

## Run locally

```bash
uvicorn app.main:app --reload
```

The database file is created automatically if it does not exist.

## Tests

```bash
pytest -q
```

## Quality checks

```bash
ruff check app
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
SQLite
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
- Test coverage

Planned:

- PostgreSQL
- Docker
- CI/CD
- Cloud Run deployment

## Notes

- `GET /goals` returns a compact list response.
- `GET /goals/{goal_id}` returns goal details plus analysis state and parsed analysis payload.
- `POST /goals/{goal_id}/plan` persists a generated plan and returns its tasks.
- `POST /goals/{goal_id}/plan` returns `409 Conflict` unless the goal has been analyzed and `feasible == true`.
- SQLite data lives outside git in `./data/goals.db`.
