"""Validation for the JSON Schema keywords used by model contracts."""

import json
import math
import re
from pathlib import Path

from aeroforge.domain.model import InvalidStructuredOutput, JsonObject

_TYPES = {
    "null": (type(None),),
    "boolean": (bool,),
    "object": (dict,),
    "array": (list,),
    "string": (str,),
    "integer": (int,),
    "number": (int, float),
}


class SchemaViolation(InvalidStructuredOutput):
    def __init__(self, path: str, keyword: str, detail: str) -> None:
        self.path = path
        self.keyword = keyword
        super().__init__(f"{path}: {detail}")


def load_schema(directory: Path, name: str) -> JsonObject:
    if not name or Path(name).name != name:
        raise ValueError(f"Invalid model schema name {name!r}")
    schema = json.loads((directory / f"{name}.json").read_bytes())
    if not isinstance(schema, dict):
        raise ValueError(f"Model schema {name!r} must be an object")
    return schema


def _invalid_constant(token: str) -> None:
    raise InvalidStructuredOutput(f"Invalid JSON constant {token}")


def _matches_type(value: object, name: str) -> bool:
    if name == "integer" and isinstance(value, float):
        return value.is_integer()
    return type(value) in _TYPES[name]


def _json_equal(value: object, candidate: object) -> bool:
    if isinstance(value, bool) or isinstance(candidate, bool):
        return type(value) is type(candidate) and value == candidate
    if isinstance(value, list) and isinstance(candidate, list):
        return len(value) == len(candidate) and all(
            _json_equal(left, right) for left, right in zip(value, candidate, strict=True)
        )
    if isinstance(value, dict) and isinstance(candidate, dict):
        return value.keys() == candidate.keys() and all(
            _json_equal(item, candidate[key]) for key, item in value.items()
        )
    return value == candidate


def validate(value: object, schema: object, path: str = "$") -> None:
    if schema is True:
        return
    if schema is False:
        raise InvalidStructuredOutput(f"{path}: value is forbidden")
    if not isinstance(schema, dict):
        raise ValueError("JSON Schema must be an object or boolean")
    types = schema.get("type")
    if isinstance(types, str):
        types = [types]
    if isinstance(value, float) and not math.isfinite(value):
        raise SchemaViolation(path, "range", "number is out of range")
    if types is not None and not any(_matches_type(value, name) for name in types):
        raise InvalidStructuredOutput(f"{path}: expected {' or '.join(types)}")
    if "enum" in schema and not any(_json_equal(value, item) for item in schema["enum"]):
        raise SchemaViolation(path, "enum", "value is outside the enum")
    if type(value) in (int, float):
        if not schema.get("minimum", -math.inf) <= value <= schema.get("maximum", math.inf):
            raise SchemaViolation(path, "range", "number is out of range")
        if "exclusiveMinimum" in schema and value <= schema["exclusiveMinimum"]:
            raise SchemaViolation(path, "range", "number is out of range")
        if "exclusiveMaximum" in schema and value >= schema["exclusiveMaximum"]:
            raise SchemaViolation(path, "range", "number is out of range")
    if isinstance(value, str) and "pattern" in schema and re.search(schema["pattern"], value) is None:
        raise SchemaViolation(path, "pattern", "string does not match the pattern")
    if isinstance(value, str) and "maxUtf8Bytes" in schema:
        try:
            size = len(value.encode("utf-8"))
        except UnicodeEncodeError as exc:
            raise SchemaViolation(path, "maxUtf8Bytes", "string is not valid UTF-8") from exc
        if size > schema["maxUtf8Bytes"]:
            raise SchemaViolation(path, "maxUtf8Bytes", "string exceeds its UTF-8 byte limit")
    if isinstance(value, (str, list)):
        lower, upper = ("minLength", "maxLength") if isinstance(value, str) else ("minItems", "maxItems")
        if not schema.get(lower, 0) <= len(value) <= schema.get(upper, math.inf):
            raise InvalidStructuredOutput(f"{path}: length is out of bounds")
    if isinstance(value, dict):
        for key in schema.get("required", []):
            if key not in value:
                raise InvalidStructuredOutput(f"{path}: missing {key!r}")
        properties = schema.get("properties", {})
        for key, item in value.items():
            rule = properties.get(key, schema.get("additionalProperties", True))
            validate(item, rule, f"{path}.{key}")
    if isinstance(value, list):
        for index, item in enumerate(value):
            validate(item, schema.get("items", True), f"{path}[{index}]")


def parse_structured(content: str, schema: JsonObject) -> object:
    try:
        value = json.loads(content, parse_constant=_invalid_constant)
    except (ValueError, RecursionError) as exc:
        raise InvalidStructuredOutput("Response is not valid JSON") from exc
    try:
        validate(value, schema)
    except RecursionError as exc:
        raise InvalidStructuredOutput("Response is nested too deeply") from exc
    return value
