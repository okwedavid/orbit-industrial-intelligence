# API reference

Base path: `/api/v1`. Interactive OpenAPI: `/api/docs`. Machine-readable schema: `/api/openapi.json`.

## Conventions

- **Auth:** `Authorization: Bearer <access_token>` on every endpoint except `/auth/register`, `/auth/login`, `/auth/refresh`, and the health checks.
- **Organisation:** `X-Organisation-Id: <uuid>` selects the organisation. It must be one the user belongs to; the API returns `403` otherwise. If omitted, the token's active organisation is used.
- **Pagination:** list endpoints return `{ "items": [...], "total": n, "page": p, "page_size": k }` — except a few reference lists (`/models`, `/asset-categories`, `/inspection-profiles`, `/twin/layouts`, `/notifications`, `/admin/members`, `/admin/audit-logs`, `/admin/data-sources`) which return plain arrays. The frontend relies on this; changing it is a breaking change.
- **Errors:** `{ "detail": "<message>" }` with a 4xx/5xx status. 5xx bodies include a `request_id` and never leak a stack trace.
- **Demo data:** resources derived from demonstration data carry `is_demo` or `is_simulated_data`.

## Health

### `GET /api/health`
Liveness. Touches no dependency.
```json
{ "status": "ok", "service": "orbit-api", "version": "1.0.0", "environment": "development" }
```

### `GET /api/ready`
Readiness. Checks Postgres and pgvector; returns `503` when either fails.
```json
{ "status": "ready", "checks": { "database": "ok", "pgvector": "ok" } }
```

## Auth

### `POST /auth/register`
```json
{ "email": "owner@example.com", "password": "…", "full_name": "Ada", "organisation_name": "Acme Works" }
```
Creates the organisation and an owner membership. Returns `TokenOut` (201). `409` on duplicate email.

### `POST /auth/login`
```json
{ "email": "…", "password": "…" }
```
Returns `TokenOut` and sets the `orbit_rt` HttpOnly refresh cookie.

**TokenOut**
```json
{
  "access_token": "…",
  "expires_in": 43200,
  "active_organisation_id": "uuid",
  "organisations": [{ "id": "uuid", "name": "…", "role": "owner", "is_demo": true }],
  "user": { "id": "uuid", "email": "…", "full_name": "…" }
}
```

### `POST /auth/refresh`
Uses the `orbit_rt` cookie. Rotates the token. `401` on absence, expiry, forgery, or **reuse** (which additionally revokes every session for the user).

### `POST /auth/logout`
Revokes the presented refresh session and clears the cookie.

### `GET /auth/me`
Returns the current user with memberships and roles.

## Registry

| Method | Path | Notes |
|---|---|---|
| GET | `/overview?days=14&facility_id=` | KPI block, inspection trend, anomaly severity mix, recent events, ingestion status, `meta.demo_mode` |
| GET/POST | `/facilities`, `/production-lines` | hierarchy |
| GET | `/asset-categories` | plain array |
| GET | `/assets?q=&status=&facility_id=&page=&page_size=` | paginated |
| POST | `/assets` | create |
| GET | `/assets/{id}` | detail + sensors + open anomaly/task counts + latest inspection |
| PATCH | `/assets/{id}` | update |
| POST | `/assets/import/csv` | CSV upload |
| GET | `/assets/export/csv` | CSV download |

**Overview KPI block**
```json
{
  "facilities": 1, "production_lines": 2, "machines": 8,
  "status_counts": { "operational": 5, "idle": 1, "under_review": 1, "maintenance": 1, "decommissioned": 0 },
  "open_findings": 9, "critical_findings": 9, "high_findings": 0,
  "active_anomalies": 74, "open_tasks": 5, "overdue_tasks": 0, "unread_notifications": 0
}
```

## Vision

| Method | Path | Notes |
|---|---|---|
| POST | `/inspections` | multipart: `asset_id`, `file`, optional `profile_id` |
| GET | `/inspections?asset_id=&decision=&page_size=` | paginated history |
| GET | `/inspections/{id}` | predictions, overlay, data_quality, provenance |
| GET | `/inspections/{id}/image` | original bytes |
| GET | `/inspections/{id}/heatmap` | heatmap PNG |
| POST | `/inspections/{id}/review` | `{ "verdict": "confirmed"\|"rejected"\|"rework", "notes": "…" }` |
| GET | `/inspections/{id}/export.csv` | per-inspection CSV (PDF comes from the Reports module: `kind=inspection`) |
| GET | `/models` | model registry (plain array) |
| GET | `/inspection-profiles` | profiles (plain array) |

`decision` is one of `pass | review | fail | unsupported`. An `unsupported` record carries the reason and **no scores**.

## Predict

| Method | Path | Notes |
|---|---|---|
| GET | `/sensors?asset_id=` | sensor definitions |
| GET | `/telemetry/series?asset_id=&hours=` | `{ series: { channel: [{ ts, value, simulated }] } }` |
| GET | `/telemetry/latest?facility_id=` | last reading per sensor |
| GET | `/telemetry/batches?page_size=` | ingestion history with quality reports |
| POST | `/telemetry/import/csv` | wide-format CSV |
| POST | `/telemetry/anomalies/scan?asset_id=&hours=` | run screening now |
| GET | `/anomalies?severity=&status=&asset_id=` | paginated event history |
| PATCH | `/anomalies/{id}?status=acknowledged\|resolved\|dismissed` | status only |

An anomaly event:
```json
{
  "id": "uuid", "asset_id": "uuid", "asset_name": "Bearing Test Rig BR-1",
  "severity": "critical", "score": 0.9817, "status": "open",
  "contributors": [{ "channel": "vibration", "z": 6.4, "value": 4.8 }],
  "model_key": "orbit-anomaly-v1", "model_version": "1.0",
  "is_simulated_data": true, "limitations": "…"
}
```
**The score is a departure rank, not a failure probability.**

## Twin

| Method | Path | Notes |
|---|---|---|
| GET | `/twin/layouts?facility_id=` | plain array |
| GET | `/twin/layouts/{id}` | layout + placed objects with live asset status |

## Intelligence

| Method | Path | Notes |
|---|---|---|
| POST | `/assistant/ask` | `{ "question": "…", "knowledge_source_id": null }` |
| POST | `/assistant/feedback` | useful / not useful |
| GET | `/assistant/suggestions` | starter questions |
| GET | `/documents` | paginated document library (metadata + indexing status) |
| POST | `/documents` | upload (multipart) |


**Ask response**
```json
{
  "answer": "…",
  "evidence_sufficient": true,
  "best_similarity": 0.216,
  "citations": [{ "document_title": "…", "page": 1, "similarity": 0.24, "document_id": "uuid" }],
  "provider": "extractive"
}
```
When `evidence_sufficient` is `false`, the answer is an explicit refusal and `citations` is empty or irrelevant — the system never fabricates an answer.

## Operations

| Method | Path | Notes |
|---|---|---|
| GET | `/tasks?status=&asset_id=&assignee_id=` | paginated |
| POST | `/tasks` | create |
| GET | `/tasks/{id}` | comments, audit, `allowed_transitions` |
| PATCH | `/tasks/{id}?status=` | transition validated against the state machine |
| POST | `/tasks/{id}/comments` | comment |
| GET | `/notifications` | current user's notifications |
| POST | `/notifications/read-all` | mark read |

## Reports

| Method | Path | Notes |
|---|---|---|
| GET | `/reports/kinds` | `machine_health`, `inspection`, `anomaly`, `maintenance`, `facility_reliability`, `activity` |
| POST | `/reports` | `{ "kind": "…", "format": "pdf"\|"csv", "days": 30, "asset_id": null, "facility_id": null }` → 201 |
| GET | `/reports` | history (plain array) |
| GET | `/reports/{id}/download` | file bytes |

## Admin

| Method | Path | Capability | Notes |
|---|---|---|---|
| GET | `/admin/organisation` | `org:read` | profile + plan limits |
| PATCH | `/admin/organisation` | `*` | update |
| GET | `/admin/members` | `admin:read` | roster (plain array) |
| POST | `/admin/members` | `*` | invite |
| PATCH | `/admin/members/{user_id}?role=` | `*` | change role |
| GET | `/admin/audit-logs` | `audit:read` | plain array |
| GET | `/admin/data-sources` | `org:read` | plain array |
| POST | `/admin/data-sources` | `*` | register a source |

`*` means Owner or Admin. See [`security.md`](security.md) for the full capability matrix.
