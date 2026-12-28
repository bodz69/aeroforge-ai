"""Rebuild the v3 roles from contracts/roles/v3/texts.json and the v1 contracts."""

import json

from aeroforge.application.model_registry import MODEL_CONTRACTS
from aeroforge.application.role_profiles import schema_prompt
from aeroforge.skills.registry import ROLES_V3_DIR, SHEET_SKILLS, V3_SKILLS, manifest


def main():
    texts = json.loads((ROLES_V3_DIR / "texts.json").read_bytes())
    if texts.keys() != V3_SKILLS:
        raise ValueError("Expected exactly the v3 skill texts")
    for name, text in texts.items():
        path = manifest(name).role_path()
        role = json.loads(path.read_bytes())
        role["instruction"] += text + "\n" + schema_prompt(MODEL_CONTRACTS, role["output_schema"])
        role["budget"].update(max_output_tokens=8192 if name in SHEET_SKILLS else 24000, deadline_s=600)
        (ROLES_V3_DIR / path.name).write_text(json.dumps(role, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
