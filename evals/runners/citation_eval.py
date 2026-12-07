"""Evaluate lexical recall and CAS-backed citation correctness."""

import json
import sys
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from aeroforge.application.knowledge import KnowledgeService
from aeroforge.domain.knowledge import CitationError, TrustTier
from aeroforge.infrastructure.artifacts.cas import FileSystemCAS
from aeroforge.infrastructure.db import connect, migrate
from aeroforge.infrastructure.db.knowledge import SqliteKnowledgeRepository

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = ROOT / "tests" / "fixtures" / "knowledge"
CASES = ROOT / "evals" / "knowledge" / "citation_set.jsonl"


def main() -> int:
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else CASES
    cases = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    matched = checked = correct = 0
    with TemporaryDirectory() as temp, closing(connect(Path(temp) / "kb.db")) as db:
        migrate(db)
        service = KnowledgeService(SqliteKnowledgeRepository(db), FileSystemCAS(temp))
        for fixture in sorted(FIXTURES.glob("*.txt")):
            service.ingest(fixture.name, fixture.read_bytes(), TrustTier.UNTRUSTED_UPLOAD, {"fixture": fixture.name})
        for case in cases:
            hits = service.search(case["query"], k=10)
            expected = (case["source"], case["chunk_ordinal"])
            matched += any((hit.source.uri, hit.ordinal) == expected for hit in hits)
            for hit in hits:
                checked += 1
                try:
                    if service.resolve_citation(hit.citation) == hit.text:
                        correct += 1
                except CitationError as exc:
                    print(f"Citation failed for {hit.source.uri} chunk {hit.ordinal} ({case['query']!r})\n{exc}")

    recall = matched / len(cases)
    correctness = correct / checked if checked else 0.0
    print(f"recall@10 = {recall:.3f} ({matched}/{len(cases)})")
    print(f"citation_correctness = {correctness:.3f} ({correct}/{checked})")
    return int(recall < 0.9 or correct != checked)


if __name__ == "__main__":
    raise SystemExit(main())
