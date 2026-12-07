"""Deterministic steps and evidence verification for the No-AI slice."""

import hashlib
import json
import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Protocol, TypedDict, cast

from aeroforge.application.artifacts import ArtifactRevision
from aeroforge.application.knowledge import KnowledgeService
from aeroforge.domain.knowledge import Citation, CitationError

STEPS = ("ingest", "answer", "requirement", "proposal", "test", "verify", "lesson", "review")


class Workflow(TypedDict):
    question: str
    documents: dict[str, str]
    producer: str
    reviewer: str


class Requirement(TypedDict):
    question: str
    acceptance_criteria: list[str]


class Quote(TypedDict):
    uri: str
    sha256: str
    ordinal: int
    start_char: int
    end_char: int
    quote: str


class SliceReader(Protocol):
    def read_blob(self, digest: str) -> bytes: ...
    def load_workflow(self) -> tuple[str, Workflow]: ...
    def load_requirement(self) -> tuple[str, Requirement]: ...
    def load_answer(self) -> tuple[str, list[Quote]]: ...
    def artifact(self, name: str) -> ArtifactRevision: ...
    def read_artifact(self, revision: ArtifactRevision) -> bytes: ...
    def resolve(self, quote: Quote) -> Citation: ...


@dataclass(frozen=True)
class Verification:
    verdict: str
    findings: tuple[str, ...]


def canonical_json(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def sha256(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def answer_question(
    question: str, knowledge: KnowledgeService, source_ids: list[str], chunk_count: int,
) -> list[Quote]:
    hits = knowledge.search(" ".join(re.findall(r"\w+", question)), k=chunk_count, version_ids=source_ids)
    if not hits:
        return []
    top = min(hits, key=lambda hit: (hit.bm25, hit.source.uri, hit.ordinal))
    citation = top.citation
    return [Quote(
        uri=top.source.uri,
        sha256=citation.content_sha256,
        ordinal=top.ordinal,
        start_char=citation.start_char,
        end_char=citation.end_char,
        quote=knowledge.resolve_citation(citation).text,
    )]


def freeze_requirement(question: str) -> Requirement:
    question = " ".join(question.splitlines())
    return Requirement(
        question=question,
        acceptance_criteria=["## Cited answer", f"Question: {question}", "Citation: "],
    )


def render_proposal(answer: list[Quote], requirement: Requirement) -> bytes:
    lines = [
        "# Proposal", "", "## Requirement", "", f"Question: {requirement['question']}",
        "", "## Cited answer", "",
    ]
    for quote in answer:
        lines.extend(_blockquote(quote["quote"]).splitlines())
        lines.extend(["", "Citation: " + canonical_json(quote).decode("utf-8"), ""])
    return "\n".join(lines).encode("utf-8")


def _blockquote(quote: str) -> str:
    return "\n".join(f"> {line}" for line in quote.splitlines())


def _citations_resolve(
    reader: SliceReader, proposal: str, documents: Mapping[str, str], answer: list[Quote],
) -> bool:
    try:
        citations = [
            cast(Quote, json.loads(line.removeprefix("Citation: ")))
            for line in proposal.splitlines() if line.startswith("Citation: ")
        ]
        for quote in citations:
            if documents.get(quote["uri"]) != quote["sha256"]:
                return False
            citation = reader.resolve(quote)
            if _blockquote(citation.quote) not in proposal:
                return False
    except (CitationError, KeyError, TypeError, ValueError):
        return False
    return bool(citations) and citations == answer


def build_evidence(reader: SliceReader) -> tuple[bytes, dict[str, bool]]:
    workflow_hash, workflow = reader.load_workflow()
    requirement_hash, requirement = reader.load_requirement()
    answer_hash, answer = reader.load_answer()
    proposal = reader.artifact("proposal")
    tests = {
        "source_integrity": False, "proposal_integrity": False,
        "acceptance_criteria": False, "citations_resolve": False,
    }
    try:
        for digest in workflow["documents"].values():
            reader.read_blob(digest)
    except (OSError, ValueError):
        pass
    else:
        tests["source_integrity"] = True

    try:
        markdown = reader.read_artifact(proposal).decode("utf-8")
    except (OSError, ValueError):
        pass
    else:
        tests["proposal_integrity"] = True
        tests["acceptance_criteria"] = all(text in markdown for text in requirement["acceptance_criteria"])
        tests["citations_resolve"] = _citations_resolve(reader, markdown, workflow["documents"], answer)

    return canonical_json({
        "input_hashes": {
            "workflow": workflow_hash,
            "documents": workflow["documents"],
            "requirement": requirement_hash,
            "answer": answer_hash,
            "proposal": proposal.content_sha256,
        },
        "tests": tests,
    }), tests


def verify_evidence(reader: SliceReader) -> Verification:
    """Independently replay the acceptance and citation checks using persisted inputs."""
    try:
        expected, tests = build_evidence(reader)
    except (OSError, ValueError, LookupError, TypeError) as exc:
        return Verification("FAIL", (f"Cannot verify persisted evidence: {exc}",))

    findings = [name for name, passed in tests.items() if not passed]
    try:
        recorded = reader.read_artifact(reader.artifact("evidence"))
    except (OSError, ValueError, LookupError):
        findings.append("evidence_integrity")
    else:
        if recorded != expected:
            findings.append("evidence_replay")
    return Verification("FAIL" if findings else "PASS", tuple(findings))


def require_independent_reviewer(producer: str, reviewer: str) -> None:
    if not producer or not reviewer or producer == reviewer:
        raise ValueError("Reviewer must be a different identity from the producer")
