"""HTTP transport for the AeroForge control plane."""

import hmac
import ipaddress
import json
import mimetypes
import re
import socket
import sqlite3
from contextlib import closing
from dataclasses import asdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import cast, get_args
from urllib.parse import parse_qs, unquote

from aeroforge.api import aero, master
from aeroforge.application.aero_requests import (
    QueueFullError,
    RequestNotFound,
    ValidationError,
    get_request,
    list_requests,
    recent_missions,
    submit_request,
)
from aeroforge.application.artifacts import ArtifactService, RevisionNotFound
from aeroforge.application.control_plane import ContentTooLarge, ControlPlane, artifact_text
from aeroforge.application.knowledge import KnowledgeService
from aeroforge.application.lessons import LessonService, LessonStatus
from aeroforge.application.skill_proposals import ProposalValidationError, list_proposals, submit_proposal
from aeroforge.application.tasks import TaskNotFound, TaskService
from aeroforge.domain.task import InvalidTransition, TaskState
from aeroforge.infrastructure.artifacts.cas import FileSystemCAS
from aeroforge.infrastructure.db import connect, migrate
from aeroforge.infrastructure.db.artifacts import SqliteArtifactRepository
from aeroforge.infrastructure.db.knowledge import SqliteKnowledgeRepository
from aeroforge.infrastructure.db.tasks import SqliteTaskRepository
from aeroforge.infrastructure.db.worker import SqliteWorkerQueue
from aeroforge.ops.health import health

TEXT_LIMIT = 1024 * 1024
PARAM_LIMIT = 16 * 1024
UI_ROOT = Path(__file__).resolve().parents[3] / "ui" / "dist"
_MIME_TYPES = {".js": "text/javascript", ".mjs": "text/javascript", ".json": "application/json"}


class RequestError(ValueError):
    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status


def _segments(path: str) -> list[str]:
    if not path.startswith("/") or re.search(r"%(?![0-9a-fA-F]{2})", path):
        raise RequestError(400, "Invalid path")
    segments = [unquote(part, errors="strict") for part in path[1:].split("/")]
    if any(
        part in {".", ".."} or "/" in part or "\\" in part or any(ord(char) < 32 for char in part)
        for part in segments
    ):
        raise RequestError(400, "Invalid path")
    return segments


def _integer(value: str, name: str, maximum: int = 2**63 - 1) -> int:
    if not re.fullmatch(r"[0-9]{1,19}", value) or not 1 <= int(value) <= maximum:
        raise RequestError(400, f"{name} must be an integer between 1 and {maximum}")
    return int(value)


def _field(body: dict[str, object], name: str) -> str:
    value = body.get(name)
    if not isinstance(value, str) or not value.strip():
        raise RequestError(400, f"{name} must be a nonempty string")
    return value


def _query_value(query: dict[str, list[str]], name: str, default: str = "") -> str:
    values = query.get(name, [default])
    if len(values) != 1:
        raise RequestError(400, f"{name} must appear at most once")
    return values[0]


class ApiConfig:
    def __init__(self, data_dir: Path, token: str, approver: str = "", *, ui_root: Path = UI_ROOT) -> None:
        self.data_dir = data_dir.resolve()
        self.database = self.data_dir / "state.sqlite3"
        legacy = self.data_dir / "uav.sqlite3"
        if not self.database.exists() and legacy.is_file():
            self.database = legacy
        self.ui_root = ui_root.resolve()
        self.token = token.encode("utf-8")
        self.approver = approver.strip()
        self.data_dir.mkdir(parents=True, exist_ok=True)
        with closing(connect(self.database)) as db:
            migrate(db)


class ApiServer(ThreadingHTTPServer):
    def __init__(
        self, host: str, port: int, data_dir: Path, *, token: str, approver: str = "",
        allow_remote: bool = False,
    ) -> None:
        host = "127.0.0.1" if host.lower() == "localhost" else host
        try:
            address = ipaddress.ip_address(host)
        except ValueError:
            address = None
        if not allow_remote and (address is None or not address.is_loopback):
            raise ValueError("Non-loopback host requires --allow-remote")
        if isinstance(address, ipaddress.IPv6Address):
            self.address_family = socket.AF_INET6
        super().__init__((host, port), ApiHandler)
        try:
            self.config = ApiConfig(data_dir, token, approver)
        except BaseException:
            self.server_close()
            raise


class ApiHandler(BaseHTTPRequestHandler):
    server: ApiServer

    def setup(self) -> None:
        self.request.settimeout(10)
        super().setup()

    def do_GET(self) -> None:
        self._dispatch()

    def do_HEAD(self) -> None:
        self._dispatch()

    def do_POST(self) -> None:
        self._dispatch()

    def _dispatch(self) -> None:
        try:
            path, _, raw_query = self.path.partition("?")
            segments = _segments(path)
            if segments[0] != "api":
                if self.command not in {"GET", "HEAD"}:
                    raise RequestError(405, "Method not allowed")
                self._static(segments)
                return
            if segments == ["api", "health"] and self.command in {"GET", "HEAD"}:
                self._json(200, health(self.server.config.data_dir, database=self.server.config.database))
                return
            if segments == ["api", "aero", "core", "params", "check"] and self.command == "POST":
                _, report = aero.check_settings(self._body(PARAM_LIMIT))
                self._json(200, report)
                return
            if segments[:2] == ["api", "aero"] and self.command == "GET":
                if segments == ["api", "aero", "core", "params"]:
                    self._json(200, aero.settings_catalog())
                    return
                config = self.server.config
                if segments == ["api", "aero", "snapshot"]:
                    with closing(connect(config.database)) as db:
                        dashboard = aero.snapshot(
                            db, FileSystemCAS(config.data_dir), config.data_dir, system_probe=aero.system_probe,
                        )
                    self._json(200, dashboard)
                    return
                if segments == ["api", "aero", "missions"]:
                    with closing(connect(config.database)) as db:
                        self._json(200, {"missions": recent_missions(db)})
                    return
                if segments == ["api", "aero", "requests"]:
                    query = parse_qs(raw_query, keep_blank_values=True, max_num_fields=32, errors="strict")
                    limit = _integer(_query_value(query, "limit", "20"), "limit", 100)
                    with closing(connect(config.database)) as db:
                        items = list_requests(db, limit=limit)
                    self._json(200, {"requests": items})
                    return
                if len(segments) == 4 and segments[2] == "requests" and segments[3]:
                    with closing(connect(config.database)) as db:
                        item = get_request(db, segments[3])
                    self._json(200, item)
                    return
                if segments == ["api", "aero", "master"]:
                    try:
                        board = master.scoreboard()
                    except (OSError, ValueError, RecursionError) as exc:
                        raise RequestError(503, "Tạm thời chưa có bảng điểm Master.") from exc
                    self._json(200, board)
                    return
                if segments == ["api", "aero", "skills"]:
                    with closing(connect(config.database)) as db:
                        items = aero.skills_catalog(db)
                    self._json(200, {"skills": items})
                    return
                if segments == ["api", "aero", "skills", "proposals"]:
                    query = parse_qs(raw_query, keep_blank_values=True, max_num_fields=32, errors="strict")
                    limit = _integer(_query_value(query, "limit", "50"), "limit", 100)
                    status_filter = _query_value(query, "status")
                    with closing(connect(config.database)) as db:
                        items = list_proposals(db, status=status_filter or None, limit=limit)
                    self._json(200, {"proposals": items})
                    return
            auth = self.headers.get_all("Authorization", [])
            scheme, _, supplied = auth[0].partition(" ") if len(auth) == 1 else ("", "", "")
            matches = hmac.compare_digest(supplied.encode("utf-8"), self.server.config.token)
            if not self.server.config.token or scheme.lower() != "bearer" or not matches:
                raise RequestError(401, "Bearer token required")
            query = parse_qs(raw_query, keep_blank_values=True, max_num_fields=32, errors="strict")
            with closing(connect(self.server.config.database)) as db:
                status, data = self._route(db, segments[1:], query)
            self._json(status, data)
        except RequestError as error:
            self._json(error.status, {"error": str(error)})
        except QueueFullError as error:
            self._json(429, {"error": str(error)})
        except (ValidationError, ProposalValidationError) as error:
            self._json(400, {"error": str(error)})
        except (TaskNotFound, RevisionNotFound, RequestNotFound, FileNotFoundError):
            self._json(404, {"error": "Not found"})
        except ContentTooLarge:
            self._json(413, {"error": "Content exceeds 1048576 bytes"})
        except UnicodeDecodeError:
            self._json(400, {"error": "Invalid UTF-8"})
        except InvalidTransition:
            self._json(409, {"error": "Action conflicts with current state"})
        except ValueError:
            self._json(400, {"error": "Invalid request"})
        except (BrokenPipeError, ConnectionResetError):
            self.close_connection = True
        except (OSError, sqlite3.Error):
            self._json(500, {"error": "Internal server error"})

    def _route(
        self, db: sqlite3.Connection, route: list[str], query: dict[str, list[str]],
    ) -> tuple[int, object]:
        cas = FileSystemCAS(self.server.config.data_dir)
        control = ControlPlane(db, TaskService(SqliteTaskRepository(db)), cas)
        if self.command == "POST":
            return self._post(db, control, route)
        if any(not part for part in route):
            raise RequestError(404, "Not found")
        match route:
            case ["aero", "core", "params", "sets"]:
                return 200, {"sets": aero.saved_settings(db)}
            case ["tasks"]:
                state = _query_value(query, "state")
                limit = _integer(_query_value(query, "limit", "100"), "limit", 1000)
                return 200, {"tasks": control.list_tasks(TaskState(state) if state else None, limit)}
            case ["tasks", task_id]:
                return 200, control.task(task_id)
            case ["artifacts", artifact_id, "revisions"]:
                return 200, {"revisions": control.revisions(artifact_id)}
            case ["artifacts", artifact_id, "revisions", rev, "content"]:
                content = artifact_text(
                    SqliteArtifactRepository(db), cas, artifact_id, _integer(rev, "revision"), TEXT_LIMIT,
                )
                return 200, {"content": content}
            case ["artifacts", artifact_id, "diff"]:
                before = _integer(_query_value(query, "from"), "from")
                after = _integer(_query_value(query, "to"), "to")
                service = ArtifactService(SqliteArtifactRepository(db), cas)
                return 200, {"diff": service.diff(artifact_id, before, after)}
            case ["knowledge", "search"]:
                knowledge = KnowledgeService(SqliteKnowledgeRepository(db), cas)
                return 200, {"hits": [asdict(hit) for hit in knowledge.search(_query_value(query, "q"))]}
            case ["lessons"]:
                lesson_status = _query_value(query, "status")
                if lesson_status and lesson_status not in get_args(LessonStatus):
                    raise RequestError(400, "Invalid lesson status")
                lessons = LessonService(db, cas, role_for=lambda _: None, regression_suites={})
                return 200, {"lessons": [asdict(lesson) for lesson in lessons.list_lessons(
                    cast(LessonStatus, lesson_status) if lesson_status else None,
                )]}
            case ["experiments"]:
                return 200, {"experiments": control.experiments()}
            case ["experiments", task_id]:
                return 200, control.experiment(task_id)
            case _:
                raise RequestError(404, "Not found")

    def _post(self, db: sqlite3.Connection, control: ControlPlane, route: list[str]) -> tuple[int, object]:
        match route:
            case ["aero", "core", "params", ("try" | "sets") as action]:
                actor = self.server.config.approver or "api"
                return aero.submit_settings(db, self._body(PARAM_LIMIT), action, actor)
            case ["aero", "requests"]:
                body = self._body()
                actor = self.server.config.approver or "api"
                return 202, submit_request(control, body, submitted_by=actor)
            case ["aero", "skills", "proposals"]:
                body = self._body()
                actor = self.server.config.approver or "api"
                return 201, submit_proposal(db, body, submitted_by=actor)
            case ["experiments"]:
                body = self._body()
                actor = self.server.config.approver or "api"
                task_id = control.enqueue_experiment(_field(body, "goal"), _field(body, "profile"), actor)
                return 202, {"task_id": task_id}
            case ["tasks", task_id, "cancel"] if task_id:
                return 200, asdict(control.cancel(task_id, SqliteWorkerQueue(db).request_cancel))
            case ["approvals", approval_id]:
                if not self.server.config.approver:
                    raise RequestError(403, "No approver identity configured for token")
                decision = _field(self._body(), "decision")
                if decision not in {"APPROVE", "REJECT"}:
                    raise RequestError(400, "decision must be APPROVE or REJECT")
                return 200, control.decide_approval(
                    _integer(approval_id, "approval ID"), decision, self.server.config.approver,
                )
            case _:
                raise RequestError(404, "Not found")

    def _body(self, limit: int = TEXT_LIMIT) -> dict[str, object]:
        lengths = self.headers.get_all("Content-Length", [])
        if self.headers.get("Transfer-Encoding") or len(lengths) != 1:
            raise RequestError(400, "A single Content-Length header is required")
        length = _integer(lengths[0], "Content-Length")
        if length > limit:
            raise RequestError(413, f"Request exceeds {limit} bytes")
        if self.headers.get_content_type() != "application/json":
            raise RequestError(415, "Expected application/json")
        data = self.rfile.read(length)
        if len(data) != length:
            raise RequestError(400, "Incomplete request body")
        try:
            body = json.loads(data.decode("utf-8"))
        except (ValueError, RecursionError) as error:
            raise RequestError(400, "Invalid JSON") from error
        if not isinstance(body, dict):
            raise RequestError(400, "Expected a JSON object")
        return body

    def _static(self, segments: list[str]) -> None:
        root = self.server.config.ui_root
        path = root.joinpath(*segments).resolve()
        if not path.is_relative_to(root):
            raise RequestError(404, "Not found")
        if path.is_dir():
            path = (path / "index.html").resolve()
        if not path.is_relative_to(root) or not path.is_file():
            raise RequestError(404, "Not found")
        content_type = _MIME_TYPES.get(path.suffix) or mimetypes.guess_type(path)[0] or "application/octet-stream"
        if content_type.startswith("text/"):
            content_type += "; charset=utf-8"
        self._send(200, content_type, path.read_bytes())

    def _json(self, status: int, data: object) -> None:
        self._send(status, "application/json; charset=utf-8", json.dumps(data, allow_nan=False).encode())

    def _send(self, status: int, content_type: str, body: bytes) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Content-Security-Policy", "default-src 'self'")
        self.send_header("X-Content-Type-Options", "nosniff")
        if content_type.startswith("application/json"):
            self.send_header("Cache-Control", "no-store")
        if status == 401:
            self.send_header("WWW-Authenticate", 'Bearer realm="AeroForge"')
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)
