# AeroForge HTTP API

```sh
python -m aeroforge.api serve --data-dir DIR --host 127.0.0.1 --port 8780
```

The server binds to loopback by default. Other hosts require `--allow-remote`.
Send `Authorization: Bearer <token>` on every API request except `GET /api/health`,
`GET /api/aero/snapshot`, `GET /api/aero/requests`, `GET /api/aero/requests/<id>`,
`GET /api/aero/skills`, and `GET /api/aero/skills/proposals`.
The server reads the token from `AEROFORGE_API_TOKEN` at startup. An unset or empty
token leaves authenticated routes unavailable. Static pages and assets are public
at the same origin under `/` and come from `ui/dist/`. The server sends
`Content-Security-Policy: default-src 'self'` and omits CORS headers.

POSTs with a body require `Content-Type: application/json`. All API responses use
UTF-8 JSON. Percent-encode path IDs as individual segments and query values as
query parameters. List responses contain an empty array for zero matches.

| Method and path | Request | Success status and response example |
| --- | --- | --- |
| `GET /api/health` | No token needed | `200` `{"db":{"ok":true,"journal_mode":"wal"},"disk":{"free_bytes":9000000,"free_percent":40.0,"warn":false},"queue":{"depth":0,"oldest_ready_age_s":null},"worker_heartbeats":[],"simulator_leases":[],"last_backup_age_s":null,"last_successful_restore_test_at":null,"model":null}` |
| `GET /api/tasks?state=READY&limit=25` | Optional exact state and limit. Default limit 100, range 1–1000. Newest tasks first. | `200` `{"tasks":[{"id":"t1","project_id":"uav","requirement_version_id":"r1","state":"READY","attempt":0,"last_error":null}]}` |
| `GET /api/tasks/t1` | Task ID | `200` `{"id":"t1","project_id":"uav","requirement_version_id":"r1","state":"READY","attempt":0,"last_error":null,"attempts":[],"audit_events":[{"id":1,"event_type":"task.transition","from_state":"DRAFT","to_state":"READY","actor":"api","created_at":"2026-12-08 10:00:00","outcome":null,"output":null,"tool":null}]}` |
| `GET /api/artifacts/a1/revisions` | Artifact ID | `200` `{"revisions":[{"artifact_id":"a1","revision":1,"content_sha256":"…","manifest_sha256":"…","manifest_json":"{\"schema_version\":1}","status":"FINALIZED"}]}` |
| `GET /api/artifacts/a1/revisions/1/content` | Positive integer revision number | `200` `{"content":"# Notes\n"}` |
| `GET /api/artifacts/a1/diff?from=1&to=2` | Two required positive integer revision numbers | `200` `{"diff":"--- a1@1\n+++ a1@2\n@@ -1 +1 @@\n-old\n+new\n"}` |
| `GET /api/knowledge/search?q=hover` | Search terms. Omitted or empty query returns zero matches. | `200` `{"hits":[{"source":{"source_id":"s1","uri":"file:///notes","trust_tier":"official"},"ordinal":0,"text":{"text":"Hover."},"citation":{"source_version_id":"v1","chunk_id":"c1","content_sha256":"…","start_char":0,"end_char":6,"quote":"Hover."},"bm25":-1.25}]}` |
| `GET /api/lessons?status=CANDIDATE` | Optional exact status. Omit it to list all lessons. | `200` `{"lessons":[{"lesson_id":"l1","status":"CANDIDATE","claim":"Check source evidence.","citations":[{"version_id":"v1","sha256":"…"}],"scope":"uav","confidence":0.9,"created_by":"research","regression_suite":"uav"}]}` |
| `GET /api/experiments` | UAV tasks, newest first | `200` `{"experiments":[{"task_id":"t1","state":"READY","run_id":"628b49d96dcde97a430dd4f597705899","admission":null,"verdict":null}]}` |
| `GET /api/experiments/t1` | UAV task ID | `200` `{"task_id":"t1","state":"READY","run_id":"628b49d96dcde97a430dd4f597705899","admission":null,"verdict":null,"contract":null,"verification_checks":[],"telemetry":[]}` |
| `POST /api/experiments` | `{"goal":"Measure hover stability in SITL","profile":"coder_primary"}` | `202` `{"task_id":"t1"}` |
| `POST /api/tasks/t1/cancel` | Empty body | `200` `{"id":"t1","state":"CANCELLED"}` |
| `POST /api/approvals/17` | `{"decision":"APPROVE"}` or `{"decision":"REJECT"}` | `200` `{"approval_id":17,"decision":"APPROVE","approver":"operator"}` |
| `GET /api/aero/snapshot` | No token needed | `200` `{"schema":"aero.snapshot.v3","generated_at":"…","system":{…},"activity":{…},"recent_events":[],"level":{"overall":{…},"definition":[…]},"skills":[…],"domains":[…],"proposals":[…],"open_requests":{…},"requests":[…],"recent_flights":[…],"learning":{…},"research":{…},"last_flight":null}` |
| `GET /api/aero/requests?limit=20` | No token needed. Optional limit, default 20, range 1–100. Newest first. | `200` `{"requests":[{"request_id":"r8c1f2a","skill":"preflight","text":"…","input":{},"status":"DONE","created_at":"…","started_at":"…","finished_at":"…","summary":"…","output":{},"safety":{"status":"PASSED","detail":"…"},"flight_task_id":null,"error":null,"routed_skill":null,"route_reason":null,"verdict":null}]}` |
| `GET /api/aero/requests/r8c1f2a` | No token needed. Request ID | `200` `{"request_id":"r8c1f2a","skill":"preflight","text":"…","input":{},"status":"DONE","created_at":"…","started_at":"…","finished_at":"…","summary":"…","output":{},"safety":{"status":"PASSED","detail":"…"},"flight_task_id":null,"error":null,"routed_skill":null,"route_reason":null,"verdict":null}` |
| `POST /api/aero/requests` | `{"skill":"<active skill>\|auto\|open","text":"…","input":{},"fly":false}` | `202` `{"request_id":"r8c1f2a","flight_task_id":null}` |
| `GET /api/aero/skills` | No token needed | `200` `{"skills":[{"name":"plan","version":1,"domain":"planning","status":"ACTIVE","accepts_requests":true,"level":{…},"bank_sizes":{"dev":50,"holdout":80}}]}` |
| `GET /api/aero/skills/proposals?status=PROPOSED&limit=50` | No token needed. Optional exact status and limit (default 50, range 1–100). Newest first. | `200` `{"proposals":[{"id":"p8c1f2a","title":"Thermal battery check","domain":"safety","description":"…","examples":[],"source":"human","status":"PROPOSED","skill_name":"battery_thermal","created_at":"…","updated_at":"…"}]}` |
| `POST /api/aero/skills/proposals` | `{"title":"…","domain":"delivery","description":"…","examples":[],"skill_name":null}` | `201` `{"id":"p8c1f2a","title":"…","domain":"delivery","description":"…","examples":[],"source":"human","status":"PROPOSED","skill_name":null,"created_at":"…","updated_at":"…"}` |

## Field details

- Task states are `DRAFT`, `READY`, `LEASED`, `RUNNING`, `VERIFYING`, `COMPLETED`,
  `FAILED`, `WAITING_APPROVAL`, `RETRY_WAIT`, `DEAD_LETTER`, `CANCELLING`,
  `CANCELLED`, and `INTERRUPTED`. A task attempt is
  `{"attempt":1,"started_at":"2026-12-08 10:00:01","finished_at":null}`.
  Attempts and audit events are chronological by attempt number and event ID.
  Audit `from_state`, `to_state`, `outcome`, `output`, and `tool` are nullable.
  When present, `output` is a string and can contain serialized JSON.
  A cancellation can return `CANCELLING` while a worker acknowledges it.
- Revisions are ordered oldest first and have status `DRAFT` or `FINALIZED`.
  `manifest_json` is a JSON string containing the manifest text. Content previews
  accept up to 1,048,576 bytes of UTF-8 content before JSON encoding.
- Knowledge search returns up to ten hits. Lesson statuses are `CANDIDATE`,
  `VALIDATED`, `REJECTED`, `STALE`, and `REVOKED`.
- The experiment `run_id` is stable for a task. `admission` is `ADMITTED`,
  `REJECTED`, or null. `verdict` is `PASS`, `FAIL`, `NOT_VERIFIED`, or null.
  `contract` contains the admitted experiment contract as a JSON object when
  available. Verification checks have the form
  `{"name":"telemetry_rate","ok":true,"detail":"Rate within bounds"}`. Telemetry
  is in sample order with at most 500 points and retains the first and last
  samples. Each point has the form `{"t":0,"north":0.1,"east":0.2,"rel_alt":1.5}`.
  Time is in seconds. Positions and relative altitude are in meters. Missing
  telemetry values are null.
- Experiment submission requires nonempty strings for `goal` and `profile`.
  The profile is a model registry key resolved by the worker. Each submission
  creates a new `uav_experiment` task in `READY`. Run the worker separately with
  the same data directory and the configured Ollama and simulator executor.
  The API uses `state.sqlite3`, or an existing `uav.sqlite3` when
  `state.sqlite3` is absent. Pass `--database DIR/uav.sqlite3` to the worker for
  the latter layout.

  ```sh
  python -m aeroforge.workers.runner --data-dir DIR --handler aeroforge.workers.uav_experiments:handle
  ```

- Approval IDs are numeric tool audit event IDs. Use events with
  `event_type: "tool.call"` and `outcome: "APPROVAL_REQUIRED"` or
  `"APPROVAL_EXPIRED"` from the task detail. Set `AEROFORGE_API_APPROVER` to
  configure the approver identity associated with the token. An approval grants
  the exact recorded tool request for 15 minutes. Each event accepts one decision.
- The health endpoint returns a diagnostic report even when a dependency is
  unhealthy. An unhealthy database may return `{"ok":false,"error":"…"}` under
  `db` and omit database-derived fields. A configured model reports
  `{"reachable":true}` or `{"reachable":false}`. Worker and simulator list
  entries are shaped as `{"worker_id":"worker1","lease_until":"2026-12-08 10:00:30"}` and
  `{"resource":"sim1","owner":"run1","lease_until":1796724000}` respectively.

- Aero human requests (`POST /api/aero/requests`) require a Bearer token; `submitted_by`
  is recorded from `AEROFORGE_API_APPROVER` (or `"api"`) and omitted from all public
  `GET /api/aero/requests` and snapshot responses. Supported skills are any `ACTIVE`
  manifest skill from `contracts/skills/*.json`, plus `"auto"` (routed by `uav_router` to
  an active skill or `"open"`, storing `routed_skill` and `route_reason`) and `"open"`
  (answered by `uav_open` with `status: "DONE"`, `verdict: "UNVERIFIED"`, never flying,
  and never used for training or lesson mining; see [Open skills](OPEN_SKILLS_AND_DELIVERY_TWIN.md) §2–3).
  Manifest skill inputs are validated against each manifest's `input_schema` (`text` ≤ 1000
  chars, ≤ 8 zones, ≤ 5 waypoints, telemetry CSV ≤ 64 KiB) and at most 5 requests may be
  `QUEUED` at once (`429` when full). For `plan`, the goal guard runs first (`REJECTED`
  with detail on violation); `fly: true` enqueues a `uav_experiment` task and returns its
  `flight_task_id`, whereas `fly: false` runs planning only. `diagnose` accepts either
  `input.flight_task_id` (resampled from a finished flight) or `input.telemetry_csv`.
  Request statuses are `QUEUED`, `RUNNING`, `DONE`, `FAILED`, and `REJECTED`.
- Aero skill registry and proposals: `GET /api/aero/skills` is public and lists every
  discovered skill manifest with its lifecycle `status` (`DRAFT`, `VALIDATED`, `BASELINED`,
  `ACTIVE`, `RETIRED`), `level`, and frozen `bank_sizes`. `POST /api/aero/skills/proposals`
  requires a Bearer token and returns `201` with a new `PROPOSED` backlog item (`source: "human"`).
  `GET /api/aero/skills/proposals` is public and lists proposals (`source: "human" | "gap"`,
  statuses `PROPOSED`, `ACCEPTED`, `BUILDING`, `VALIDATED`, `ACTIVE`, `REJECTED`). Gap-mined
  proposals are automatically created when at least 3 completed open requests share the same
  `suggested_skill`. Snapshot `aero.snapshot.v3` is additive over v2 and adds `domains[]`,
  `proposals[]`, and `open_requests`.
- All route errors return `{"error":"message"}`. Status codes are `400` for invalid
  input or encoding, `401` for missing or invalid credentials, `403` for a token
  with no configured approver on the approval route, `404` for missing resources,
  `409` for state or approval conflicts, `413` for oversized content or request
  bodies, `415` for a POST body sent without the required media type, `429` when the
  Aero request queue is full, and `500` for storage failures.

## Simulator deployment

The UAV worker uses `AEROFORGE_SIM_HOST` as the simulator SSH alias. The
executor defaults to `aeroforge-server` when the variable is unset. On
`aeroforge-server`, the systemd deployment sets
`AEROFORGE_SIM_HOST=aeroforge-sim` to use loopback SSH. See the
[systemd setup](../deploy/systemd/README.md) for database initialization and
the worker environment.
