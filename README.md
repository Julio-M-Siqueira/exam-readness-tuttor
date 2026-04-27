# Study State

Local-first study-state management for an adaptive exam tutor. The project keeps
persistent state in Notion, generates compact session-start context for a Custom
GPT, records end-of-session updates, and exposes a small FastAPI surface for GPT
Actions.

Exam priority is data-driven:

- Add each course exam through the Custom GPT Action.
- The active course is the course with the nearest upcoming exam date.
- Past exam coverage pace uses the stored `Focus Start` date for that exam.
- Every daily practice session must include a Past Exam block

## Setup

```powershell
uv sync
Copy-Item .env.example .env
```

Fill `.env` with your Notion integration token, database IDs, and a long random
`STUDY_STATE_API_KEY`. Do not commit `.env`; it is ignored by Git.

Run the connection check:

```powershell
uv run study-state init-check
```

## Notion Databases

Create four Notion databases and share each one with your Notion integration.
The CLI expects these exact property names.

### Topics

| Property | Type |
| --- | --- |
| Name | Title |
| Course | Select |
| Topic | Text |
| Subtopic | Text |
| Strength Score | Number |
| Estimated Strength | Select: weak, moderate, strong |
| Stability | Select: stable, unstable, fragile |
| Last Seen | Date |
| Last Result | Select: correct, incorrect, partial |
| Reasoning Quality | Select: strong, acceptable, weak |
| Difficulty | Select: easy, ok, hard |
| Error Types | Multi-select |
| Notes | Text |
| Review Priority | Number |

### Past Exams

| Property | Type |
| --- | --- |
| Name | Title |
| Course | Select |
| Exam Source | Text |
| Year | Number |
| Session | Text |
| Zone | Text |
| Question ID | Text |
| Topic | Text |
| Subtopic | Text |
| Status | Select: unseen, seen, correct, incorrect, fragile |
| Reasoning Quality | Select: strong, acceptable, weak |
| Last Attempt | Date |
| Needs Revisit | Checkbox |
| Notes | Text |

### Sessions

| Property | Type |
| --- | --- |
| Name | Title |
| Date | Date |
| Course Focus | Select |
| Blocks Completed | Multi-select |
| Topics Touched | Text |
| Errors Observed | Multi-select |
| Topics Strengthened | Text |
| Topics Marked Fragile | Text |
| Past Exam Questions Completed | Text |
| Next Session Anchor | Text |
| Full Simulation | Checkbox |
| Notes | Text |

### Exams

| Property | Type |
| --- | --- |
| Name | Title |
| Course | Select |
| Exam Date | Date |
| Focus Start | Date |
| Exam Source | Text |
| Paper File Paths | Text |
| Commentary File Paths | Text |
| Imported At | Date |
| Question Count | Number |
| Notes | Text |

## CLI Usage

The CLI is operational and read-only. It deliberately does not expose manual
state-mutation commands for session updates, topic updates, past exam updates,
or exam imports. Those changes must happen through authenticated Custom GPT
Actions.

Run the local API server:

```powershell
uv run study-state api serve --host 127.0.0.1 --port 8000
```

Print a richer terminal report:

```powershell
uv run study-state report
```

## Architecture

The package is split by responsibility:

- `schemas/`: Pydantic domain schemas and external API request/response schemas.
- `stores/`: persistence contracts and storage adapters, including Notion and local file storage.
- `api.py`: FastAPI app composition, authentication, and route wiring.
- `services.py`: application use cases shared by API routes.
- `analytics.py`, `parsing.py`, `prompts.py`: pure behavior for prioritization, summary parsing, and snapshot rendering.
- `cli.py`: operational commands only; study-state mutation is API-only.

## Custom GPT API

Expose the API server to your Custom GPT through a tunnel such as ngrok or
cloudflared, then configure the GPT Action with bearer auth:

```http
Authorization: Bearer <STUDY_STATE_API_KEY>
```

Endpoints:

- `GET /health`
- `GET /api/snapshot`
- `POST /api/sessions/end`
- `POST /api/courses`
- `POST /api/exams`

The Custom GPT should call `GET /api/snapshot` at the start of a daily lesson.
At the end of every daily lesson, it must call `POST /api/sessions/end` with the
session summary. That endpoint automatically records the session, updates clear
topic state, updates clear past-exam question state, and refreshes the derived
knowledge-gap state used by the next snapshot.

GPT Actions send uploaded files as JSON file references in `openaiFileIdRefs`.
Use `POST /api/courses` to add a new course exam with its paper/commentaries.
The first file is treated as the paper; later files are treated as examiner
commentaries. `POST /api/exams` is kept for exam imports and uses the same
payload shape.

Minimal OpenAPI fragment:

```yaml
paths:
  /api/snapshot:
    get:
      operationId: getStudySnapshot
      security:
        - bearerAuth: []
      responses:
        "200":
          description: Current study-state snapshot
  /api/sessions/end:
    post:
      operationId: recordEndSession
      security:
        - bearerAuth: []
      requestBody:
        required: true
        content:
          application/json:
            schema:
              type: object
              required: [summary_markdown]
              properties:
                summary_markdown:
                  type: string
                date:
                  type: string
                  format: date
                course_focus:
                  type: string
      responses:
        "200":
          description: Session recorded and state updated
  /api/courses:
    post:
      operationId: createCourse
      security:
        - bearerAuth: []
      requestBody:
        required: true
        content:
          application/json:
            schema:
              type: object
              required: [course, exam_name, exam_date]
              properties:
                course:
                  type: string
                exam_name:
                  type: string
                exam_date:
                  type: string
                  format: date
                focus_start:
                  type: string
                  format: date
                notes:
                  type: string
                openaiFileIdRefs:
                  type: array
                  items:
                    type: object
      responses:
        "200":
          description: Course exam registered
  /api/exams:
    post:
      operationId: addExam
      security:
        - bearerAuth: []
      requestBody:
        required: true
        content:
          application/json:
            schema:
              type: object
              required: [course, exam_name, exam_date]
              properties:
                course:
                  type: string
                exam_name:
                  type: string
                exam_date:
                  type: string
                  format: date
                focus_start:
                  type: string
                  format: date
                notes:
                  type: string
                openaiFileIdRefs:
                  type: array
                  items:
                    type: object
      responses:
        "200":
          description: Exam registered
components:
  securitySchemes:
    bearerAuth:
      type: http
      scheme: bearer
```

## Example Workflow

1. Run `uv run study-state api serve --host 127.0.0.1 --port 8000`.
2. Expose the local server through your tunnel URL.
3. The Custom GPT calls `GET /api/snapshot` to start the lesson.
4. You study through the daily lesson in the Custom GPT.
5. The Custom GPT calls `POST /api/sessions/end` before ending the lesson.
6. The next lesson starts from the automatically updated Notion state.

## Development

```powershell
uv run pytest
uv run ruff check .
uv run ruff format .
uv run study-state --help
```

The `doc/` folder contains the exam rules and knowledge priors. It is read as
project knowledge, not as dynamic state; dynamic knowledge gaps are derived from
Notion records.
