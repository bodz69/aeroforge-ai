"""Skill proposals backlog, gap miner, and lifecycle event tracking."""

import json
import re
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from typing import Any, Literal, get_args
from uuid import uuid4

from aeroforge.skills.registry import SKILLS, SkillStatus

type Row = dict[str, Any]
type ProposalSource = Literal["human", "gap"]
type ProposalStatus = Literal["PROPOSED", "ACCEPTED", "BUILDING", "VALIDATED", "ACTIVE", "REJECTED"]

PROPOSAL_STATUSES: tuple[str, ...] = get_args(ProposalStatus.__value__)
GAP_THRESHOLD = 3
MAX_TITLE_LEN = 200
MAX_DESCRIPTION_LEN = 2000
MAX_EXAMPLES = 10
MAX_EXAMPLE_STR_LEN = 500
MAX_EXAMPLE_OBJ_BYTES = 2048

_SLUG_RE = re.compile(r"^[a-z][a-z0-9_]{0,63}$")


class ProposalValidationError(ValueError):
    """Skill proposal payload failed validation."""


def _now() -> str:
    return datetime.now(UTC).isoformat()


@contextmanager
def _transaction(db: sqlite3.Connection) -> Iterator[None]:
    if not db.in_transaction:
        db.execute("BEGIN IMMEDIATE")
        with db:
            yield
        return
    savepoint = "prop_" + uuid4().hex
    db.execute(f"SAVEPOINT {savepoint}")
    try:
        yield
    except BaseException:
        db.execute(f"ROLLBACK TO {savepoint}")
        raise
    finally:
        db.execute(f"RELEASE {savepoint}")


def normalize_suggested_skill(raw: object) -> str | None:
    """Normalize a model-suggested skill slug, or return None if empty/invalid."""
    if not isinstance(raw, str):
        return None
    slug = re.sub(r"[\s-]+", "_", raw.strip().lower()).strip("_")
    return slug if _SLUG_RE.fullmatch(slug) else None


def _validate_examples(raw: object) -> list[Any]:
    if raw is None:
        return []
    if not isinstance(raw, list):
        raise ProposalValidationError("examples must be a list")
    if len(raw) > MAX_EXAMPLES:
        raise ProposalValidationError(f"examples must contain at most {MAX_EXAMPLES} items")
    items: list[Any] = []
    for index, item in enumerate(raw):
        if isinstance(item, str):
            trimmed = item.strip()
            if not trimmed or len(trimmed) > MAX_EXAMPLE_STR_LEN:
                raise ProposalValidationError(
                    f"examples[{index}] must be a nonempty string up to {MAX_EXAMPLE_STR_LEN} characters"
                )
            items.append(trimmed)
        elif isinstance(item, dict):
            try:
                encoded = json.dumps(item, ensure_ascii=False, allow_nan=False).encode("utf-8")
            except (TypeError, ValueError) as exc:
                raise ProposalValidationError(f"examples[{index}] must be valid JSON") from exc
            if len(encoded) > MAX_EXAMPLE_OBJ_BYTES:
                raise ProposalValidationError(f"examples[{index}] exceeds {MAX_EXAMPLE_OBJ_BYTES} bytes")
            items.append(item)
        else:
            raise ProposalValidationError(f"examples[{index}] must be a string or object")
    return items


def validate_proposal(body: dict[str, object]) -> tuple[str, str, str, list[Any], str | None]:
    extra = body.keys() - {"title", "domain", "description", "examples", "skill_name"}
    if extra:
        raise ProposalValidationError(f"Unexpected proposal fields: {', '.join(sorted(extra))}")
    raw_title = body.get("title")
    if not isinstance(raw_title, str) or not raw_title.strip() or len(raw_title.strip()) > MAX_TITLE_LEN:
        raise ProposalValidationError(f"title must be a nonempty string up to {MAX_TITLE_LEN} characters")
    raw_domain = body.get("domain")
    if not isinstance(raw_domain, str) or not _SLUG_RE.fullmatch(raw_domain.strip()):
        raise ProposalValidationError("domain must be a lowercase slug (e.g. 'delivery')")
    raw_desc = body.get("description")
    if not isinstance(raw_desc, str) or not raw_desc.strip() or len(raw_desc.strip()) > MAX_DESCRIPTION_LEN:
        raise ProposalValidationError(
            f"description must be a nonempty string up to {MAX_DESCRIPTION_LEN} characters"
        )
    examples = _validate_examples(body.get("examples"))
    raw_skill_name = body.get("skill_name")
    skill_name: str | None = None
    if raw_skill_name is not None:
        if not isinstance(raw_skill_name, str) or not _SLUG_RE.fullmatch(raw_skill_name.strip()):
            raise ProposalValidationError("skill_name must be null or a lowercase slug")
        skill_name = raw_skill_name.strip()
    return raw_title.strip(), raw_domain.strip(), raw_desc.strip(), examples, skill_name


_PUBLIC_COLUMNS = (
    "id, title, domain, description, examples_json, source, status, skill_name, created_at, updated_at"
)


def _format_proposal(columns: list[str], values: tuple[Any, ...]) -> Row:
    raw = dict(zip(columns, values, strict=True))
    return {
        "id": raw["id"],
        "title": raw["title"],
        "domain": raw["domain"],
        "description": raw["description"],
        "examples": json.loads(raw["examples_json"]),
        "source": raw["source"],
        "status": raw["status"],
        "skill_name": raw["skill_name"],
        "created_at": raw["created_at"],
        "updated_at": raw["updated_at"],
    }


def submit_proposal(db: sqlite3.Connection, body: dict[str, object], *, submitted_by: str) -> Row:
    """Validate and persist a human-submitted skill proposal."""
    title, domain, description, examples, skill_name = validate_proposal(body)
    proposal_id = "p" + uuid4().hex[:11]
    now = _now()
    examples_json = json.dumps(examples, ensure_ascii=False, allow_nan=False)
    with _transaction(db):
        db.execute(
            """INSERT INTO aero_skill_proposals
               (id, title, domain, description, examples_json, source, status,
                skill_name, submitted_by, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, 'human', 'PROPOSED', ?, ?, ?, ?)""",
            (proposal_id, title, domain, description, examples_json, skill_name, submitted_by, now, now),
        )
        db.execute(
            "INSERT INTO aero_events (at, level, type, text, ref) VALUES (?, 'info', 'proposal', ?, ?)",
            (now, f"Đề xuất kỹ năng mới #{proposal_id}: {title}", proposal_id),
        )
    return {
        "id": proposal_id,
        "title": title,
        "domain": domain,
        "description": description,
        "examples": examples,
        "source": "human",
        "status": "PROPOSED",
        "skill_name": skill_name,
        "created_at": now,
        "updated_at": now,
    }


def list_proposals(
    db: sqlite3.Connection, *, status: str | None = None, limit: int = 50,
) -> list[Row]:
    """Return skill proposals newest first without submitted_by."""
    if status is not None:
        if status not in PROPOSAL_STATUSES:
            raise ProposalValidationError(f"Invalid proposal status: {status}")
        cursor = db.execute(
            f"SELECT {_PUBLIC_COLUMNS} FROM aero_skill_proposals "
            "WHERE status = ? ORDER BY created_at DESC, rowid DESC LIMIT ?",
            (status, limit),
        )
    else:
        cursor = db.execute(
            f"SELECT {_PUBLIC_COLUMNS} FROM aero_skill_proposals ORDER BY created_at DESC, rowid DESC LIMIT ?",
            (limit,),
        )
    columns = [col[0] for col in cursor.description]
    return [_format_proposal(columns, row) for row in cursor.fetchall()]


def mine_skill_gaps(db: sqlite3.Connection, *, threshold: int = GAP_THRESHOLD) -> list[Row]:
    """Create gap-sourced proposals when >= threshold open requests suggest the same skill."""
    if threshold < 1:
        raise ValueError("threshold must be at least 1")
    created: list[Row] = []
    with _transaction(db):
        candidates = db.execute(
            """SELECT suggested_skill, count(*) AS cnt
               FROM aero_requests
               WHERE (skill = 'open' OR routed_skill = 'open')
                 AND status = 'DONE'
                 AND suggested_skill IS NOT NULL
               GROUP BY suggested_skill
               HAVING count(*) >= ?
               ORDER BY cnt DESC, suggested_skill ASC""",
            (threshold,),
        ).fetchall()
        for raw_slug, count in candidates:
            slug = normalize_suggested_skill(raw_slug)
            if slug is None or slug in SKILLS:
                continue
            existing = db.execute(
                "SELECT 1 FROM aero_skill_proposals WHERE skill_name = ? LIMIT 1",
                (slug,),
            ).fetchone()
            if existing is not None:
                continue
            sample_rows = db.execute(
                """SELECT text FROM aero_requests
                   WHERE (skill = 'open' OR routed_skill = 'open')
                     AND status = 'DONE'
                     AND suggested_skill = ?
                   ORDER BY created_at DESC, rowid DESC LIMIT 5""",
                (raw_slug,),
            ).fetchall()
            examples = [str(row[0])[:MAX_EXAMPLE_STR_LEN] for row in sample_rows if row[0]]
            proposal_id = "p" + uuid4().hex[:11]
            now = _now()
            title = slug.replace("_", " ").capitalize()
            description = f"Auto-proposed from {int(count)} open requests suggesting '{slug}'."
            db.execute(
                """INSERT INTO aero_skill_proposals
                   (id, title, domain, description, examples_json, source, status,
                    skill_name, submitted_by, created_at, updated_at)
                   VALUES (?, ?, 'general', ?, ?, 'gap', 'PROPOSED', ?, 'gap_miner', ?, ?)""",
                (proposal_id, title, description, json.dumps(examples, ensure_ascii=False), slug, now, now),
            )
            db.execute(
                "INSERT INTO aero_events (at, level, type, text, ref) VALUES (?, 'info', 'proposal', ?, ?)",
                (now, f"Phát hiện khoảng trống kỹ năng ({count} yêu cầu): {slug}", proposal_id),
            )
            created.append({
                "id": proposal_id,
                "title": title,
                "domain": "general",
                "description": description,
                "examples": examples,
                "source": "gap",
                "status": "PROPOSED",
                "skill_name": slug,
                "created_at": now,
                "updated_at": now,
            })
    return created


def record_skill_event(
    db: sqlite3.Connection,
    skill_name: str,
    from_status: SkillStatus | None,
    to_status: SkillStatus,
    actor: str,
    *,
    reason: str | None = None,
    evidence: Row | None = None,
) -> int:
    """Append a skill lifecycle transition event to aero_skill_events."""
    now = _now()
    evidence_json = json.dumps(evidence, ensure_ascii=False, allow_nan=False) if evidence is not None else None
    with _transaction(db):
        cursor = db.execute(
            """INSERT INTO aero_skill_events
               (skill_name, from_status, to_status, actor, reason, evidence_json, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (skill_name, from_status, to_status, actor, reason, evidence_json, now),
        )
        assert cursor.lastrowid is not None
        return int(cursor.lastrowid)
