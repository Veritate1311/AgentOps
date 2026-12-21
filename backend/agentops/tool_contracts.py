"""Bounded, inline tool contracts and fixed read-only local operations."""

import json
from typing import Literal
from jsonschema import Draft202012Validator, SchemaError
from pydantic import Field, field_validator, model_validator

from .agents import StrictModel, ExternalConfiguration

EMPTY = {"type": "object", "properties": {}, "additionalProperties": False}
BUILTINS = {
    "utc_time": {
        "label": "UTC time",
        "input": EMPTY,
        "output": {
            "type": "object",
            "properties": {"utc": {"type": "string", "format": "date-time"}},
            "required": ["utc"],
            "additionalProperties": False,
        },
    },
    "text_stats": {
        "label": "Text statistics",
        "input": {
            "type": "object",
            "properties": {"text": {"type": "string", "maxLength": 8000}},
            "required": ["text"],
            "additionalProperties": False,
        },
        "output": {
            "type": "object",
            "properties": {
                key: {"type": "integer", "minimum": 0} for key in ["characters", "words", "lines"]
            },
            "required": ["characters", "words", "lines"],
            "additionalProperties": False,
        },
    },
}


def checked_schema(value):
    if not isinstance(value, dict):
        raise ValueError("Provide a JSON Schema object")
    try:
        encoded = json.dumps(value, allow_nan=False)
    except (ValueError, TypeError, RecursionError):
        raise ValueError("Schema must contain finite JSON values")
    if len(encoded.encode()) > 32768:
        raise ValueError("Schema exceeds 32 KiB")
    count = 0

    def walk(node, depth=0):
        nonlocal count
        count += 1
        if depth > 12 or count > 2000:
            raise ValueError("Schema is too deeply nested or complex")
        if isinstance(node, dict):
            if any(key in node for key in ["$ref", "$dynamicRef", "$recursiveRef"]):
                raise ValueError("Use inline schemas without references")
            if "$schema" in node and node["$schema"] != "https://json-schema.org/draft/2020-12/schema":
                raise ValueError("Use Draft 2020-12 schemas")
            for item in node.values():
                walk(item, depth + 1)
        elif isinstance(node, list):
            for item in node:
                walk(item, depth + 1)

    walk(value)
    try:
        Draft202012Validator.check_schema(value)
    except (SchemaError, RecursionError):
        raise ValueError("Invalid Draft 2020-12 JSON Schema")
    return value


class BuiltinConfig(StrictModel):
    operation: Literal["utc_time", "text_stats"]


class HttpConfig(StrictModel):
    endpoint: str = Field(max_length=1000)
    method: Literal["GET", "HEAD", "POST", "PUT", "PATCH", "DELETE"] = "GET"

    @field_validator("endpoint")
    @classmethod
    def endpoint_metadata(cls, value):
        return ExternalConfiguration.endpoint_metadata_only(value)


class DatabaseConfig(StrictModel):
    connection_label: str = Field(min_length=1, max_length=100)
    purpose: str = Field(default="", max_length=1000)


class KnowledgeConfig(StrictModel):
    source_label: str = Field(min_length=1, max_length=100)


class McpConfig(StrictModel):
    server_label: str = Field(min_length=1, max_length=100)
    tool_name: str = Field(min_length=1, max_length=100)


class ToolFields(StrictModel):
    name: str = Field(min_length=1, max_length=100)
    description: str = Field(default="", max_length=1000)
    owner_id: str | None = Field(default=None, max_length=36)
    kind: Literal["builtin", "http", "database", "knowledge", "mcp"]
    risk: Literal["low", "medium", "high"] = "low"
    effect: Literal["read_only", "write"] = "read_only"
    enabled: bool = Field(default=True, strict=True)
    configuration: dict
    input_schema: dict | None = None
    output_schema: dict | None = None

    @model_validator(mode="after")
    def contract(self):
        cls = {
            "builtin": BuiltinConfig,
            "http": HttpConfig,
            "database": DatabaseConfig,
            "knowledge": KnowledgeConfig,
            "mcp": McpConfig,
        }[self.kind]
        self.configuration = cls.model_validate(self.configuration).model_dump()
        if self.kind in {"builtin", "database", "knowledge"} and self.effect != "read_only":
            raise ValueError("This tool kind is read-only in this increment")
        if self.kind == "http" and self.configuration["method"] not in {"GET", "HEAD"}:
            self.effect = "write"
        if self.kind == "builtin":
            definition = BUILTINS[self.configuration["operation"]]
            if self.input_schema is not None and self.input_schema != definition["input"]:
                raise ValueError("Built-in input schema cannot be changed")
            if self.output_schema is not None and self.output_schema != definition["output"]:
                raise ValueError("Built-in output schema cannot be changed")
            self.input_schema = definition["input"]
            self.output_schema = definition["output"]
        if self.input_schema is None or self.output_schema is None:
            raise ValueError("Provide input and output schemas")
        checked_schema(self.input_schema)
        checked_schema(self.output_schema)
        if self.input_schema.get("type") != "object":
            raise ValueError("Input schema must have type object")
        return self
