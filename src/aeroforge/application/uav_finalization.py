"""Decide a worker attempt from its published UAV verification artifacts."""

import json

from aeroforge.application.artifacts import ArtifactCAS
from aeroforge.application.tasks import TaskReason
from aeroforge.domain.artifact import IntegrityError


def verification_failure(
    cas: ArtifactCAS, result_digest: str | None, verification_digest: str | None, token: int,
) -> TaskReason | None:
    try:
        if not isinstance(result_digest, str) or not isinstance(verification_digest, str):
            raise IntegrityError("Finalized result.json and verification.json are required")
        result = json.loads(cas.get(result_digest))
        if not isinstance(result, dict) or result.get("admission") != "ADMITTED":
            raise IntegrityError("result.json must describe an admitted experiment")
        # Reports published before fencing tokens were recorded still have the digest binding.
        if "fencing_token" in result:
            report_token = result["fencing_token"]
            if type(report_token) is not int or report_token != token:
                raise IntegrityError("result.json belongs to a different worker lease")
        hashes = result.get("artifact_hashes")
        if not isinstance(hashes, dict) or hashes.get("verification.json") != verification_digest:
            raise IntegrityError("result.json does not match the finalized verification.json digest")
        verification = json.loads(cas.get(verification_digest))
        verdict = verification.get("verdict") if isinstance(verification, dict) else None
        if verdict == "PASS":
            return None
        if verdict in ("FAIL", "NOT_VERIFIED"):
            return TaskReason(verdict, f"Independent UAV verification returned {verdict}")
        raise IntegrityError("verification.json has no recognized verdict")
    except (OSError, ValueError, RecursionError) as error:
        return TaskReason("NOT_VERIFIED", str(error))
