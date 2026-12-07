import copy
import json
import logging
import re
from typing import Any

logger = logging.getLogger("espet-backend.api.normalizer")

_LEAKED_VALUE_PREFIX_RE = re.compile(r"^\s*<value#[0-9a-fA-F]{4,16}>(?:\r?\n)?")
_LEAKED_VALUE_SUFFIX_RE = re.compile(r"(?:\r?\n)?</value(?:#[0-9a-fA-F]{4,16})?>\s*$")
_UPSTREAM_TOOL_VALIDATION_ERR_RE = re.compile(
    r"(?:^|\n)\s*(?:⚠️\s*)?Could not execute tool\(s\):|"
    r'"[a-zA-Z0-9_.-]+":\s*(?:value\s+"[^"]*"\s+not in enum\s+\[|expected\s+(?:integer|number|boolean)\b)',
    re.IGNORECASE,
)


def upstream_error_needs_type_relaxation(resp_text: str) -> bool:
    """Return True when the upstream validation error rejected a scalar type rather than only an enum."""
    try:
        payload = json.loads(resp_text)
        content = ((payload.get("choices") or [{}])[0].get("message") or {}).get("content") or ""
    except (ValueError, IndexError, TypeError, AttributeError):
        return False
    low = str(content).lower()
    return "expected " in low and "not in enum" not in low


def strip_leaked_value_tags(value: Any) -> Any:
    """Strip leaked upstream proxy `<value#hex>` delimiters from tool arguments."""
    if isinstance(value, str):
        cleaned = _LEAKED_VALUE_PREFIX_RE.sub("", value, count=1)
        cleaned = _LEAKED_VALUE_SUFFIX_RE.sub("", cleaned, count=1)
        return cleaned
    if isinstance(value, list):
        return [strip_leaked_value_tags(item) for item in value]
    if isinstance(value, dict):
        return {k: strip_leaked_value_tags(v) for k, v in value.items()}
    return value


def is_upstream_tool_validation_error(resp_text: str) -> bool:
    """Detect upstream OpenAI-compatible gateway tool schema rejection returned as text."""
    try:
        payload = json.loads(resp_text)
        message = (payload.get("choices") or [{}])[0].get("message") or {}
    except (ValueError, IndexError, TypeError, AttributeError):
        return False
    if message.get("tool_calls"):
        return False
    content = message.get("content")
    return isinstance(content, str) and bool(_UPSTREAM_TOOL_VALIDATION_ERR_RE.search(content))


def _relax_schema_node(node: Any, *, strip_types: bool) -> None:
    if not isinstance(node, dict):
        return

    enum_vals = node.pop("enum", None)
    if isinstance(enum_vals, list) and enum_vals:
        choices = ", ".join(repr(v) for v in enum_vals)
        desc = str(node.get("description") or "").strip()
        if "Allowed values:" not in desc:
            suffix = f"Allowed values: {choices}."
            node["description"] = f"{desc} {suffix}".strip() if desc else suffix

    if strip_types and node.get("type") in ("integer", "number", "boolean") and "properties" not in node:
        orig_type = node["type"]
        node["type"] = "string"
        for constraint in ("minimum", "maximum", "exclusiveMinimum", "exclusiveMaximum", "multipleOf"):
            node.pop(constraint, None)
        desc = str(node.get("description") or "").strip()
        hint = f"({orig_type})"
        if hint not in desc:
            node["description"] = f"{desc} {hint}".strip() if desc else hint
    elif strip_types and node.get("type") == "string":
        for constraint in ("pattern", "format", "minLength", "maxLength"):
            node.pop(constraint, None)

    props = node.get("properties")
    if isinstance(props, dict):
        for prop_schema in props.values():
            _relax_schema_node(prop_schema, strip_types=strip_types)

    for key in ("items", "additionalProperties"):
        if isinstance(node.get(key), dict):
            _relax_schema_node(node[key], strip_types=strip_types)

    for key in ("anyOf", "oneOf", "allOf"):
        variants = node.get(key)
        if isinstance(variants, list):
            for variant in variants:
                _relax_schema_node(variant, strip_types=strip_types)


def relax_tool_schemas(tools: list, *, strip_types: bool = False) -> list:
    """Return a copy of OpenAI tool specs with `enum` (and optionally scalar types) relaxed."""
    relaxed = copy.deepcopy(tools)
    for entry in relaxed:
        if not isinstance(entry, dict):
            continue
        fn = entry.get("function") if isinstance(entry.get("function"), dict) else entry
        params = fn.get("parameters")
        if isinstance(params, dict):
            _relax_schema_node(params, strip_types=strip_types)
    return relaxed


def _tool_properties_map(tools: list | None) -> dict[str, dict]:
    mapping: dict[str, dict] = {}
    if not isinstance(tools, list):
        return mapping
    for entry in tools:
        if not isinstance(entry, dict):
            continue
        fn = entry.get("function") if isinstance(entry.get("function"), dict) else entry
        name = fn.get("name")
        params = fn.get("parameters")
        props = params.get("properties") if isinstance(params, dict) else None
        if isinstance(name, str) and isinstance(props, dict):
            mapping[name] = props
    return mapping


def _coerce_scalar_for_schema(value: Any, schema: Any) -> Any:
    if not isinstance(value, str) or not isinstance(schema, dict):
        return value
    target_type = schema.get("type")
    stripped = value.strip()
    if target_type == "integer":
        if re.fullmatch(r"[+-]?\d+", stripped):
            return int(stripped)
    elif target_type == "number":
        if re.fullmatch(r"[+-]?(?:\d+\.?\d*|\.\d+)", stripped):
            num = float(stripped)
            return int(num) if num.is_integer() and "." not in stripped else num
    elif target_type == "boolean":
        low = stripped.lower()
        if low == "true":
            return True
        if low == "false":
            return False
    return value


def sanitize_llm_tool_calls_response(resp_text: str, tools: list | None = None) -> str:
    """Strip leaked `<value#hex>` tags from OpenAI `tool_calls` and restore typed scalars."""
    try:
        payload = json.loads(resp_text)
        calls = payload["choices"][0]["message"].get("tool_calls") or []
    except (ValueError, KeyError, IndexError, TypeError, AttributeError):
        return resp_text
    if not isinstance(calls, list) or not calls:
        return resp_text

    props_by_tool = _tool_properties_map(tools)
    changed = False

    for call in calls:
        if not isinstance(call, dict):
            continue
        fn = call.get("function")
        if not isinstance(fn, dict):
            continue

        raw_name = fn.get("name")
        if isinstance(raw_name, str):
            clean_name = strip_leaked_value_tags(raw_name)
            if clean_name != raw_name:
                fn["name"] = clean_name
                changed = True

        raw_args = fn.get("arguments")
        parsed_args: Any = None
        if isinstance(raw_args, str):
            try:
                parsed_args = json.loads(raw_args)
            except ValueError:
                cleaned_raw = strip_leaked_value_tags(raw_args)
                if cleaned_raw != raw_args:
                    fn["arguments"] = cleaned_raw
                    changed = True
                continue
        elif isinstance(raw_args, dict):
            parsed_args = raw_args
        else:
            continue

        cleaned_args = strip_leaked_value_tags(parsed_args)
        tool_props = props_by_tool.get(fn.get("name") or "")
        if isinstance(cleaned_args, dict) and isinstance(tool_props, dict):
            for key, val in list(cleaned_args.items()):
                if key in tool_props:
                    cleaned_args[key] = _coerce_scalar_for_schema(val, tool_props[key])

        if cleaned_args != parsed_args or isinstance(raw_args, dict):
            fn["arguments"] = json.dumps(cleaned_args, ensure_ascii=False)
            changed = True

    return json.dumps(payload, ensure_ascii=False) if changed else resp_text

# Common hallucinations by small models (e.g. Gemma-4-e2b)
COMMON_ALIASES = {
    "recipient": "to",
    "email": "to",
    "start": "startTime",
    "end": "endTime",
    "title": "summary",       # Calendar uses summary, models often use title
    "desc": "description",
    "body": "text",           # Some tools use text instead of body
    "message": "text",
    "content": "text"
}

def snake_to_camel(snake_str: str) -> str:
    """Converts 'start_time' -> 'startTime'"""
    components = snake_str.split('_')
    if not components:
        return snake_str
    return components[0] + ''.join(x.title() for x in components[1:])

def normalize_arguments(tool_name: str, arguments: dict, registry) -> dict:
    """
    First pass: proactively fix parameters before sending to MCP server.
    Converts snake_case to camelCase and maps common synonyms.
    """
    if not arguments:
        return arguments

    tool_schema = registry.lookup(tool_name)
    if not tool_schema or not tool_schema.input_schema:
        return arguments

    properties = tool_schema.input_schema.get("properties", {})
    normalized = {}

    for key, val in arguments.items():
        # 1. Exact match (already correct)
        if key in properties:
            normalized[key] = val
            continue
            
        # 2. Try snake_case -> camelCase mapping
        camel_key = snake_to_camel(key)
        if camel_key in properties:
            logger.info(f"[Normalizer] Fixed '{key}' -> '{camel_key}' for tool {tool_name}")
            normalized[camel_key] = val
            continue
            
        # 3. Try common aliases (recipient -> to)
        alias_key = COMMON_ALIASES.get(key.lower())
        if alias_key and alias_key in properties:
            logger.info(f"[Normalizer] Aliased '{key}' -> '{alias_key}' for tool {tool_name}")
            normalized[alias_key] = val
            continue
            
        # 4. No mapping found, pass it through
        normalized[key] = val
        
    return normalized

def auto_recover_arguments(arguments: dict, error_message: str, tool_name: str, registry) -> dict | None:
    """
    Second pass: parse the MCP server error and attempt to fix arguments.
    Returns fixed arguments dict if a fix was applied, else None.
    """
    # Look for common MCP error patterns like: "Missing required property: to" 
    # or "Missing required property 'to'"
    missing_prop_match = re.search(r"missing required property[: ]+['\"]?([a-zA-Z0-9_]+)['\"]?", error_message, re.IGNORECASE)
    if not missing_prop_match:
        return None
        
    missing_prop = missing_prop_match.group(1)
    
    # Are there any arguments we provided that didn't match the schema?
    # We might have passed 'receiver' instead of 'to'
    tool_schema = registry.lookup(tool_name)
    if not tool_schema or not tool_schema.input_schema:
        return None
        
    properties = tool_schema.input_schema.get("properties", {})
    
    # Identify keys in arguments that are NOT in properties
    unmapped_keys = [k for k in arguments.keys() if k not in properties]
    
    if len(unmapped_keys) == 1:
        # We only have one unmapped key, and exactly one missing required property.
        # It's highly likely they correspond to each other!
        wrong_key = unmapped_keys[0]
        logger.info(f"[Auto-Recovery] Attempting to map unknown key '{wrong_key}' to missing required property '{missing_prop}'")
        
        recovered = dict(arguments)
        val = recovered.pop(wrong_key)
        recovered[missing_prop] = val
        return recovered
        
    # If there are multiple unmapped keys, we don't blindly map.
    return None
