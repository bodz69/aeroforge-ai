"""Review lesson candidates and retrieve the lessons that passed verification."""

import hashlib
import json
import re
import sqlite3
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, cast
from uuid import uuid4

from aeroforge.application.artifacts import ArtifactCAS
from aeroforge.domain.knowledge import SourceVersion, TrustTier

LessonStatus = Literal["CANDIDATE", "VALIDATED", "REJECTED", "STALE", "REVOKED"]
_DEFAULT_POLICY = Path(__file__).resolve().parents[3] / "policies" / "knowledge.v1.json"
_TRUST_TIERS = (
    TrustTier.UNTRUSTED_UPLOAD,
    TrustTier.GENERAL_WEB,
    TrustTier.VENDOR_BLOG,
    TrustTier.TECHNICAL_PREPRINT,
    TrustTier.PEER_REVIEWED,
    TrustTier.OFFICIAL,
)


class PromotionDenied(ValueError):
    """A required review check failed."""

    def __init__(self, reason_code: str) -> None:
        self.reason_code = reason_code
        super().__init__(reason_code)


@dataclass(frozen=True)
class SourceRef:
    """A pinned source version or an artifact revision identified by artifact_id@revision."""

    version_id: str
    sha256: str


@dataclass(frozen=True)
class Lesson:
    lesson_id: str
    status: LessonStatus
    claim: str
    citations: tuple[SourceRef, ...]
    scope: str
    confidence: float
    created_by: str
    regression_suite: str


def _references(raw: str) -> tuple[SourceRef, ...]:
    try:
        refs = json.loads(raw)
        if not isinstance(refs, list) or not refs or not all(_valid_ref(ref) for ref in refs):
            raise ValueError("Expected pinned evidence references")
        return tuple(SourceRef(ref["version_id"], ref["sha256"]) for ref in refs)
    except (TypeError, ValueError) as exc:
        raise PromotionDenied("provenance_invalid") from exc


def _valid_ref(ref: object) -> bool:
    return (
        isinstance(ref, dict)
        and isinstance(ref.get("version_id"), str)
        and bool(ref["version_id"])
        and isinstance(ref.get("sha256"), str)
        and re.fullmatch(r"[0-9a-f]{64}", ref["sha256"]) is not None
    )


def _lesson(row: sqlite3.Row) -> Lesson:
    return Lesson(
        row["lesson_id"], cast(LessonStatus, row["status"]), row["claim"],
        _references(row["source_refs_json"]), row["scope"], row["confidence"],
        row["created_by"], row["regression_suite"],
    )


class LessonService:
    """Review on behalf of the authenticated actor supplied by the host."""

    def __init__(
        self,
        db: sqlite3.Connection,
        cas: ArtifactCAS,
        *,
        role_for: Callable[[str], str | None],
        regression_suites: Mapping[str, Callable[[Lesson], bool]],
        policy_path: Path = _DEFAULT_POLICY,
        actor_id: str | None = None,
    ) -> None:
        self._db = db
        self._cas = cas
        self._role_for = role_for
        self._regression_suites = dict(regression_suites)
        self._policy_path = policy_path
        self._actor_id = actor_id

    def _execute(self, sql: str, params: tuple[object, ...] = ()) -> sqlite3.Cursor:
        cursor = self._db.cursor()
        cursor.row_factory = cast(Callable[[sqlite3.Cursor, sqlite3.Row], object], sqlite3.Row)
        return cursor.execute(sql, params)

    @contextmanager
    def _transaction(self) -> Iterator[None]:
        if not self._db.in_transaction:
            with self._db:
                self._db.execute("BEGIN IMMEDIATE")
                yield
            return

        savepoint = "lesson_" + uuid4().hex
        self._db.execute(f"SAVEPOINT {savepoint}")
        try:
            yield
        except BaseException:
            self._db.execute(f"ROLLBACK TO {savepoint}")
            raise
        finally:
            self._db.execute(f"RELEASE {savepoint}")

    def _get(self, lesson_id: str) -> sqlite3.Row:
        row = self._execute(
            "SELECT * FROM lesson_candidates WHERE lesson_id = ?", (lesson_id,),
        ).fetchone()
        if row is None:
            raise PromotionDenied("lesson_not_found")
        return cast(sqlite3.Row, row)

    def _reviewer(self, reviewer_id: str | None) -> str:
        if (
            not reviewer_id or reviewer_id != self._actor_id
            or self._role_for(reviewer_id) != "reviewer"
        ):
            raise PromotionDenied("reviewer_role_required")
        return reviewer_id

    def _verify_bytes(self, ref: SourceRef) -> None:
        if hashlib.sha256(self._cas.get(ref.sha256)).hexdigest() != ref.sha256:
            raise ValueError("Referenced CAS bytes failed SHA-256 verification")

    def _artifact_producers(self, ref: SourceRef) -> set[str]:
        artifact_id, _, revision = ref.version_id.rpartition("@")
        if not artifact_id or not re.fullmatch(r"[1-9][0-9]{0,18}", revision):
            raise ValueError("Unknown evidence version")
        artifact = self._execute(
            """SELECT manifest_json, manifest_sha256 FROM artifact_revisions
               WHERE artifact_id = ? AND revision = ? AND content_sha256 = ?
                 AND status = 'FINALIZED'""",
            (artifact_id, revision, ref.sha256),
        ).fetchone()
        if artifact is None:
            raise ValueError("Unknown finalized artifact revision")
        manifest = artifact["manifest_json"].encode("utf-8")
        if hashlib.sha256(manifest).hexdigest() != artifact["manifest_sha256"]:
            raise ValueError("Artifact manifest failed SHA-256 verification")
        fields = json.loads(manifest)
        if not isinstance(fields, dict) or fields.get("content_sha256") != ref.sha256:
            raise ValueError("Artifact manifest does not match the reference")
        producer = fields.get("producer_task")
        if not isinstance(producer, str) or not producer:
            raise ValueError("Artifact manifest is missing its producer")
        # The manifest pins the task. The task audit identifies the workers that ran it.
        workers = self._execute(
            """SELECT actor FROM audit_events
               WHERE task_id = ? AND to_state = 'RUNNING'""",
            (producer,),
        )
        return {producer, *(row["actor"] for row in workers)}

    def _provenance(self, lesson: Lesson) -> tuple[set[TrustTier], set[str]]:
        tiers: set[TrustTier] = set()
        producers: set[str] = set()
        try:
            for ref in lesson.citations:
                self._verify_bytes(ref)
                source = self._execute(
                    """SELECT version.content_sha256, version.provenance_json, source.trust_tier,
                              EXISTS (SELECT 1 FROM source_versions AS newer
                                      WHERE newer.source_id = version.source_id
                                        AND newer.version_order > version.version_order) AS superseded
                       FROM source_versions AS version JOIN sources AS source USING (source_id)
                       WHERE version.source_version_id = ?""",
                    (ref.version_id,),
                ).fetchone()
                if source is None:
                    producers.update(self._artifact_producers(ref))
                    continue
                if source["content_sha256"] != ref.sha256:
                    raise ValueError("Source version does not match the reference")
                if source["superseded"]:
                    raise PromotionDenied("source_superseded")
                tiers.add(TrustTier(source["trust_tier"]))
                provenance = json.loads(source["provenance_json"])
                if isinstance(provenance, dict):
                    for field in ("producer", "producer_id"):
                        if field in provenance:
                            producer = provenance[field]
                            if not isinstance(producer, str) or not producer:
                                raise ValueError("Invalid source producer identity")
                            producers.add(producer)
        except PromotionDenied:
            raise
        except (OSError, TypeError, ValueError) as exc:
            raise PromotionDenied("provenance_invalid") from exc
        if not tiers:
            raise PromotionDenied("provenance_invalid")
        return tiers, producers

    def _check_policy(self, lesson: Lesson, tiers: set[TrustTier]) -> str:
        try:
            content = self._policy_path.read_bytes()
            policy = json.loads(content)
            scopes = policy["allowed_scopes"]
            confidence = policy["min_confidence"]
            tier = TrustTier(policy["min_source_trust_tier"])
            if (
                not isinstance(scopes, list)
                or any(not isinstance(scope, str) for scope in scopes)
                or type(confidence) not in (int, float)
                or not 0 <= confidence <= 1
            ):
                raise ValueError("Invalid knowledge policy fields")
        except (OSError, TypeError, ValueError, KeyError) as exc:
            raise PromotionDenied("policy_invalid") from exc
        if (
            lesson.scope not in scopes
            or not confidence <= lesson.confidence <= 1
            or any(_TRUST_TIERS.index(source) < _TRUST_TIERS.index(tier) for source in tiers)
        ):
            raise PromotionDenied("policy_denied")
        return hashlib.sha256(content).hexdigest()

    def _regression_passes(self, lesson: Lesson) -> bool:
        suite = self._regression_suites.get(lesson.regression_suite)
        if suite is None:
            raise PromotionDenied("regression_suite_missing")
        try:
            return suite(lesson) is True
        except Exception:
            return False

    def _check_promotion(self, lesson: Lesson, reviewer_id: str) -> str:
        if reviewer_id == lesson.created_by:
            raise PromotionDenied("reviewer_not_independent")
        tiers, producers = self._provenance(lesson)
        if reviewer_id in producers:
            raise PromotionDenied("reviewer_not_independent")
        if not self._regression_passes(lesson):
            raise PromotionDenied("regression_failed")
        return self._check_policy(lesson, tiers)

    def _record(
        self, row: sqlite3.Row, actor: str, to_status: LessonStatus, reason: str,
        *, actor_role: str | None = None, policy_sha256: str | None = None,
        rollback_to_event_id: int | None = None,
    ) -> int:
        cursor = self._execute(
            """INSERT INTO lesson_events
                   (lesson_id, actor, actor_role, from_status, to_status, reason,
                    evidence_refs_json, policy_sha256, rollback_to_event_id)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (row["lesson_id"], actor, actor_role, row["status"], to_status, reason,
             row["source_refs_json"], policy_sha256, rollback_to_event_id),
        )
        assert cursor.lastrowid is not None
        return cursor.lastrowid

    def promote(self, lesson_id: str, reviewer_id: str) -> int:
        reviewer = self._reviewer(reviewer_id)
        with self._transaction():
            row = self._get(lesson_id)
            if row["status"] != "CANDIDATE":
                raise PromotionDenied("invalid_transition")
            policy_sha256 = self._check_promotion(_lesson(row), reviewer)
            return self._record(
                row, reviewer, "VALIDATED", "promoted",
                actor_role="reviewer", policy_sha256=policy_sha256,
            )

    def reject(self, lesson_id: str, reviewer_id: str, reason: str = "rejected") -> int:
        reviewer = self._reviewer(reviewer_id)
        with self._transaction():
            row = self._get(lesson_id)
            if row["status"] != "CANDIDATE":
                raise PromotionDenied("invalid_transition")
            return self._record(row, reviewer, "REJECTED", reason, actor_role="reviewer")

    def revoke(self, lesson_id: str, reviewer_id: str, reason: str = "manual_revocation") -> int:
        reviewer = self._reviewer(reviewer_id)
        with self._transaction():
            row = self._get(lesson_id)
            if row["status"] != "VALIDATED":
                raise PromotionDenied("invalid_transition")
            return self._record(row, reviewer, "REVOKED", reason, actor_role="reviewer")

    def recheck_regression(self, lesson_id: str) -> int | None:
        """Revoke a validated lesson if its registered regression no longer passes."""
        with self._transaction():
            row = self._get(lesson_id)
            if row["status"] != "VALIDATED":
                raise PromotionDenied("invalid_transition")
            try:
                if self._regression_passes(_lesson(row)):
                    return None
            except PromotionDenied as exc:
                reason = exc.reason_code
            else:
                reason = "regression_failed"
            return self._record(row, "regression_runner", "REVOKED", reason)

    def rollback(self, lesson_id: str, to_event_id: int, *, reviewer_id: str | None = None) -> int:
        """Restore the target event's resulting status and audit the restoration."""
        reviewer = self._reviewer(reviewer_id if reviewer_id is not None else self._actor_id)
        with self._transaction():
            row = self._get(lesson_id)
            target = self._execute(
                "SELECT to_status FROM lesson_events WHERE lesson_id = ? AND event_id = ?",
                (lesson_id, to_event_id),
            ).fetchone()
            if target is None:
                raise PromotionDenied("rollback_target_not_found")
            status = cast(LessonStatus, target["to_status"])
            policy_sha256 = (
                self._check_promotion(_lesson(row), reviewer) if status == "VALIDATED" else None
            )
            return self._record(
                row, reviewer, status, "rollback", actor_role="reviewer",
                policy_sha256=policy_sha256, rollback_to_event_id=to_event_id,
            )

    def on_source_ingested(self, version: SourceVersion) -> None:
        """Reconcile a stored version idempotently. Normal ingestion does this in SQLite."""
        with self._transaction():
            self._execute(
                """INSERT INTO lesson_events
                       (lesson_id, actor, from_status, to_status, reason, evidence_refs_json)
                   SELECT lesson_id, 'source_ingest', 'VALIDATED', 'STALE', 'source_superseded',
                          json_insert(source_refs_json, '$[#]', json_object(
                              'version_id', version.source_version_id, 'sha256', version.content_sha256))
                   FROM lesson_source_supersessions JOIN source_versions AS version USING (source_version_id)
                   WHERE version.source_version_id = ? AND version.source_id = ?
                     AND version.content_sha256 = ?""",
                (version.source_version_id, version.source_id, version.content_sha256),
            )

    def list_lessons(self, status: LessonStatus | None = None) -> list[Lesson]:
        return [
            _lesson(row)
            for row in self._execute(
                "SELECT * FROM lesson_candidates WHERE (? IS NULL OR status = ?) ORDER BY lesson_id",
                (status, status),
            )
        ]

    def verified_knowledge(self, query: str) -> list[Lesson]:
        """Search validated claims by case-insensitive terms and return their pinned citations."""
        terms = set(re.findall(r"\w+", query.casefold()))
        if not terms:
            return []
        return [
            _lesson(row)
            for row in self._execute(
                "SELECT * FROM lesson_candidates WHERE status = 'VALIDATED' ORDER BY lesson_id",
            )
            if terms.intersection(re.findall(r"\w+", row["claim"].casefold()))
        ]
