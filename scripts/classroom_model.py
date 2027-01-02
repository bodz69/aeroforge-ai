"""One classroom v1 request through the installed v3 role's Gateway. No repair."""

import json
from dataclasses import asdict

from aeroforge.application.model_gateway import Gateway
from aeroforge.application.model_registry import ModelRegistry
from aeroforge.application.slice import canonical_json
from aeroforge.domain.model import ModelRequest, ModelTrace
from aeroforge.infrastructure.model_gateway.ollama import OllamaProvider
from aeroforge.skills.registry import V3_PROFILE

if __package__:
    from .classroom_io import serve
    from .classroom_sheet import SOLVERS, TOKEN, Worksheet
else:
    from classroom_io import serve
    from classroom_sheet import SOLVERS, TOKEN, Worksheet


def answer(payload):
    if payload.keys() != {"messages", "profile", "schema", "budget"} or payload["profile"] != V3_PROFILE:
        raise ValueError("Expected classroom v1 request and live profile")
    messages = payload["messages"]
    if not isinstance(messages, list) or len(messages) != 2:
        raise ValueError("Expected two messages")
    for message, role in zip(messages, ("system", "user"), strict=True):
        if (not isinstance(message, dict) or message.keys() != {"role", "content"}
                or message["role"] != role or not isinstance(message["content"], str)):
            raise ValueError("Expected system and user text")
    schema = canonical_json(payload["schema"])
    for name in SOLVERS:
        sheet = Worksheet(name)
        if canonical_json(sheet.schema) == schema:
            break
    else:
        raise ValueError("Unknown classroom schema")
    budget = sheet.role.model_budget
    if payload["budget"] != asdict(budget):
        raise ValueError("Expected installed role budget")
    chars = sum(len(json.dumps(m, ensure_ascii=False, separators=(",", ":"))) for m in messages)
    tokens = len(TOKEN.findall("\n".join(m["content"] for m in messages)))
    estimate = max((chars + 3) // 4, tokens)
    if estimate >= budget.max_input_tokens or estimate + budget.max_output_tokens >= 32768:
        raise ValueError("Prompt limit exceeded")
    request = ModelRequest(V3_PROFILE, messages, sheet.role.output_schema, [], budget, ModelTrace("classroom", 1))
    gateway = Gateway(ModelRegistry.load(), {"ollama": OllamaProvider()}, lambda _: None)
    return gateway.call(request, repair_invalid=False).parsed


if __name__ == "__main__":
    raise SystemExit(serve(answer))
