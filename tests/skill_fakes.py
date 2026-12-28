from aeroforge.application.model_registry import MODEL_CONTRACTS
from aeroforge.application.model_schema import load_schema
from aeroforge.skills.registry import role_for


def empty_sheet(skill):
    """Supply the required v3 work fields without changing the answer being graded."""
    schema = load_schema(MODEL_CONTRACTS, role_for(skill, answer_format="v3").output_schema)
    steps = schema["properties"]["sheet"]["properties"]
    return {name: "" if step["type"] == "string" else [] for name, step in steps.items()}
