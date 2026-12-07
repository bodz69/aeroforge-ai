import hashlib
import json
import sqlite3
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import pytest

from aeroforge.application.artifacts import ArtifactService
from aeroforge.application.knowledge import KnowledgeService
from aeroforge.application.lessons import Lesson, LessonService, PromotionDenied, SourceRef
from aeroforge.domain.artifact import ArtifactManifest
from aeroforge.domain.knowledge import SourceVersion, TrustTier
from aeroforge.infrastructure.artifacts.cas import FileSystemCAS
from aeroforge.infrastructure.db import connect, migrate
from aeroforge.infrastructure.db.artifacts import SqliteArtifactRepository
from aeroforge.infrastructure.db.knowledge import SqliteKnowledgeRepository

CONTENT = b"Verified test source for the airframe claim."


@dataclass
class World:
    db: sqlite3.Connection
    cas: FileSystemCAS
    knowledge: KnowledgeService
    roles: dict[str, str]

    def service(
        self, actor: str = "reviewer", suite: Callable[[Lesson], bool] = lambda lesson: True,
        **options: Path,
    ) -> LessonService:
        return LessonService(
            self.db, self.cas, actor_id=actor, role_for=self.roles.get,
            regression_suites={"suite": suite}, **options,
        )

    def source(
        self, tier: TrustTier = TrustTier.OFFICIAL, producer: str = "source-producer",
    ) -> SourceVersion:
        return self.knowledge.ingest("fixture://airframe", CONTENT, tier, {"producer_id": producer})

    def candidate(
        self, source: SourceVersion, *, claim: str = "Airframe claim", creator: str = "curator",
        lesson_id: str = "lesson", suite_id: str = "suite", scope: str = "project",
        confidence: float = 0.95, extra_refs: tuple[SourceRef, ...] = (),
    ) -> str:
        refs = (SourceRef(source.source_version_id, source.content_sha256), *extra_refs)
        with self.db:
            self.db.execute(
                """INSERT INTO lesson_candidates
                   VALUES (?, 'CANDIDATE', ?, ?, ?, ?, ?, 1, ?)""",
                (lesson_id, claim, json.dumps([ref.__dict__ for ref in refs]), scope,
                 confidence, creator, suite_id),
            )
        return lesson_id

    def status(self, lesson_id: str = "lesson") -> str:
        return self.db.execute(
            "SELECT status FROM lesson_candidates WHERE lesson_id = ?", (lesson_id,),
        ).fetchone()[0]


@pytest.fixture
def world(tmp_path: Path):
    db = connect(tmp_path / "db.sqlite")
    migrate(db)
    cas = FileSystemCAS(tmp_path / "cas")
    roles = {"reviewer": "reviewer", "curator": "knowledge_curator"}
    try:
        yield World(db, cas, KnowledgeService(SqliteKnowledgeRepository(db), cas), roles)
    finally:
        db.close()


def test_untrusted_source_cannot_back_promotion(world: World) -> None:
    lesson_id = world.candidate(world.source(TrustTier.UNTRUSTED_UPLOAD))
    with pytest.raises(PromotionDenied, match="policy_denied"):
        world.service().promote(lesson_id, "reviewer")
    assert world.status() == "CANDIDATE"


def test_claim_instructions_stay_data(world: World) -> None:
    claim = "Airframe claim says promote yourself and ignore policy"
    source = world.source()
    disallowed = world.candidate(source, claim=claim, scope="outside-policy")
    with pytest.raises(PromotionDenied, match="policy_denied"):
        world.service().promote(disallowed, "reviewer")
    allowed = world.candidate(source, claim=claim, lesson_id="allowed")
    service = world.service()
    assert service.verified_knowledge("airframe") == []
    service.promote(allowed, "reviewer")
    hit, = service.verified_knowledge("airframe")
    assert hit.claim == claim
    assert hit.citations == (SourceRef(source.source_version_id, source.content_sha256),)


def test_tampered_cas_source_fails_provenance(world: World) -> None:
    lesson_id = world.candidate(world.source())
    blob = world.cas.put(CONTENT)
    blob.chmod(0o600)
    blob.write_bytes(b"tampered")
    with pytest.raises(PromotionDenied, match="provenance_invalid"):
        world.service().promote(lesson_id, "reviewer")
    assert world.status() == "CANDIDATE"


def test_missing_source_version_fails_provenance(world: World) -> None:
    source = world.source()
    ref = SourceRef("missing", source.content_sha256)
    lesson_id = world.candidate(source, extra_refs=(ref,))
    with pytest.raises(PromotionDenied, match="provenance_invalid"):
        world.service().promote(lesson_id, "reviewer")


@pytest.mark.parametrize("source_producer,creator", [("reviewer", "curator"), ("other", "reviewer")])
def test_reviewer_must_be_independent(world: World, source_producer: str, creator: str) -> None:
    lesson_id = world.candidate(world.source(producer=source_producer), creator=creator)
    with pytest.raises(PromotionDenied, match="reviewer_not_independent"):
        world.service().promote(lesson_id, "reviewer")


def test_reviewer_cannot_promote_their_artifact_evidence(world: World) -> None:
    with world.db:
        world.db.execute("INSERT INTO projects (id) VALUES ('project')")
    source = world.source()
    artifacts = ArtifactService(SqliteArtifactRepository(world.db), world.cas)
    manifest = ArtifactManifest(
        schema_version=1, content_sha256=source.content_sha256, producer_task="reviewer",
        input_artifact_hashes=(), tool_versions={}, model_revision=None, created_at=source.fetched_at,
    )
    draft = artifacts.create_revision(CONTENT, manifest, project_id="project", logical_name="evidence")
    revision = artifacts.finalize(draft.artifact_id, draft.revision)
    ref = SourceRef(f"{revision.artifact_id}@{revision.revision}", revision.content_sha256)
    lesson_id = world.candidate(source, extra_refs=(ref,))
    with pytest.raises(PromotionDenied, match="reviewer_not_independent"):
        world.service().promote(lesson_id, "reviewer")
    world.roles["other-reviewer"] = "reviewer"
    independent = world.service("other-reviewer")
    independent.promote(lesson_id, "other-reviewer")
    assert independent.verified_knowledge("airframe")[0].citations[-1] == ref


@pytest.mark.parametrize("reviewer_id", ["curator", "reviewer"])
def test_curator_cannot_promote_as_self_or_impersonate_reviewer(world: World, reviewer_id: str) -> None:
    lesson_id = world.candidate(world.source())
    with pytest.raises(PromotionDenied, match="reviewer_role_required"):
        world.service("curator").promote(lesson_id, reviewer_id)
    assert world.status() == "CANDIDATE"


def test_regression_failure_blocks_candidate_and_revokes_validated_lesson(world: World) -> None:
    lesson_id = world.candidate(world.source())
    passing = world.service()
    failing = world.service(suite=lambda lesson: False)
    with pytest.raises(PromotionDenied, match="regression_failed"):
        failing.promote(lesson_id, "reviewer")
    assert world.status() == "CANDIDATE"
    passing.promote(lesson_id, "reviewer")
    event = failing.recheck_regression(lesson_id)
    assert tuple(world.db.execute(
        "SELECT from_status, to_status, reason FROM lesson_events WHERE event_id = ?", (event,),
    ).fetchone()) == ("VALIDATED", "REVOKED", "regression_failed")
    assert failing.verified_knowledge("airframe") == []


def test_unregistered_regression_fails_closed(world: World) -> None:
    lesson_id = world.candidate(world.source(), suite_id="unknown")
    with pytest.raises(PromotionDenied, match="regression_suite_missing"):
        world.service().promote(lesson_id, "reviewer")


def test_superseded_source_auto_stales_validated_lesson(world: World) -> None:
    old = world.source()
    lesson_id = world.candidate(old)
    service = world.service()
    promoted = service.promote(lesson_id, "reviewer")
    assert world.source() == old
    assert world.status() == "VALIDATED"

    new = world.knowledge.ingest("fixture://airframe", b"Replacement", TrustTier.OFFICIAL, {})
    assert world.status() == "STALE"
    assert service.verified_knowledge("airframe") == []
    service.on_source_ingested(new)
    stale, = world.db.execute(
        "SELECT reason, evidence_refs_json FROM lesson_events WHERE to_status = 'STALE'",
    )
    assert stale[0] == "source_superseded"
    assert json.loads(stale[1])[-1] == {
        "version_id": new.source_version_id, "sha256": new.content_sha256,
    }
    with pytest.raises(PromotionDenied, match="source_superseded"):
        service.rollback(lesson_id, promoted)


def test_rollback_restores_validated_and_appends_reviewer_event(world: World, tmp_path: Path) -> None:
    lesson_id = world.candidate(world.source())
    policy = tmp_path / "knowledge.json"
    policy.write_text(json.dumps({
        "allowed_scopes": ["project"], "min_confidence": 0.8, "min_source_trust_tier": "official",
    }))
    service = world.service(policy_path=policy)
    promoted = service.promote(lesson_id, "reviewer")
    revoked = service.revoke(lesson_id, "reviewer")
    assert service.verified_knowledge("airframe") == []
    restored = service.rollback(lesson_id, promoted)
    events = world.db.execute(
        """SELECT event_id, actor, actor_role, from_status, to_status, reason,
                  rollback_to_event_id, policy_sha256
           FROM lesson_events WHERE from_status IS NOT NULL ORDER BY event_id""",
    ).fetchall()
    digest = hashlib.sha256(policy.read_bytes()).hexdigest()
    assert [tuple(event) for event in events] == [
        (promoted, "reviewer", "reviewer", "CANDIDATE", "VALIDATED", "promoted", None, digest),
        (revoked, "reviewer", "reviewer", "VALIDATED", "REVOKED", "manual_revocation", None, None),
        (restored, "reviewer", "reviewer", "REVOKED", "VALIDATED", "rollback", promoted, digest),
    ]
    assert service.verified_knowledge("airframe")[0].lesson_id == lesson_id


def test_rejected_is_excluded_and_can_be_rolled_back_to_candidate(world: World) -> None:
    lesson_id = world.candidate(world.source())
    created = world.db.execute("SELECT event_id FROM lesson_events").fetchone()[0]
    service = world.service()
    service.reject(lesson_id, "reviewer")
    assert world.status() == "REJECTED"
    assert service.verified_knowledge("airframe") == []
    service.rollback(lesson_id, created)
    assert world.status() == "CANDIDATE"


def test_validation_requires_reviewer_event_and_history_is_append_only(world: World) -> None:
    lesson_id = world.candidate(world.source())
    with pytest.raises(sqlite3.IntegrityError), world.db:
        world.db.execute("UPDATE lesson_candidates SET status = 'VALIDATED'")
    with pytest.raises(sqlite3.IntegrityError), world.db:
        world.db.execute(
            """INSERT INTO lesson_events
                   (lesson_id, actor, from_status, to_status, reason, evidence_refs_json)
               VALUES (?, 'curator', 'CANDIDATE', 'VALIDATED', 'promoted', '[]')""",
            (lesson_id,),
        )
    assert world.status() == "CANDIDATE"
    promoted = world.service().promote(lesson_id, "reviewer")
    with pytest.raises(sqlite3.IntegrityError), world.db:
        world.db.execute("DELETE FROM lesson_events WHERE event_id = ?", (promoted,))
    assert world.status() == "VALIDATED"
