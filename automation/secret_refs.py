"""Secret-reference helpers for playbook config (M3).

Secret-bearing playbook config values may be stored as environment references
using the strict syntax ``${env:UPPER_SNAKE_VAR}``. Normal reads mask secret
fields; execution resolves references just-in-time and fails closed when a
reference is missing or invalid.

Secret fields are either declared explicitly with the non-secret
``__secretFields`` metadata list (JSON paths such as ``url``, ``body`` or
``headers.Authorization``) or inferred from well-known header names. Header names
are matched case-insensitively for inference but stored verbatim.

No secret value is logged or included in exception messages.
"""

from __future__ import annotations

import copy
import os
import re
from collections.abc import Mapping
from typing import Any

from automation.executor import ActionError

REF_RE = re.compile(r"^\$\{env:([A-Z][A-Z0-9_]*)\}$")
REF_LIKE_RE = re.compile(r"^\$\{[^}]*\}$")
ENV_NAME_RE = re.compile(r"^[A-Z][A-Z0-9_]*$")
SECRET_FIELDS_KEY = "__secretFields"  # noqa: S105 — metadata key, not a credential
MASK = "<redacted>"
LEGACY_LITERAL_WARNING = "Contains a stored literal secret; rotate and replace with ${env:VAR}."

_HEADER_PREFIX = "headers."

#: Header names that are secret-bearing by convention. Used only to infer masking/default
#: metadata; operators can still declare any ``headers.*`` path explicitly.
SECRET_HEADER_NAMES: frozenset[str] = frozenset(
    {
        "authorization",
        "proxy-authorization",
        "x-authorization",
        "cookie",
        "set-cookie",
        "x-api-key",
        "api-key",
        "apikey",
        "x-auth-token",
        "x-access-token",
        "x-csrf-token",
        "x-xsrf-token",
        "x-amz-security-token",
        "x-goog-api-key",
        "x-hub-signature",
        "x-hub-signature-256",
        "x-signature",
        "x-api-token",
        "private-token",
        "x-gitlab-token",
        "x-github-token",
    }
)

_SECRET_HEADER_SUFFIXES = ("-token", "-secret", "-api-key", "-apikey", "-password")


def is_secret_header_name(name: object) -> bool:
    """Whether a header name conventionally carries a credential."""
    if not isinstance(name, str):
        return False
    key = name.strip().lower()
    if not key:
        return False
    if key in SECRET_HEADER_NAMES:
        return True
    return key.endswith(_SECRET_HEADER_SUFFIXES)


def is_secret_ref(value: object) -> bool:
    return isinstance(value, str) and REF_RE.fullmatch(value) is not None


def parse_secret_ref(value: str) -> str | None:
    match = REF_RE.fullmatch(value)
    return match.group(1) if match else None


def validate_secret_ref(value: str) -> str | None:
    name = parse_secret_ref(value)
    if name is None or not ENV_NAME_RE.fullmatch(name):
        return "must use ${env:UPPER_SNAKE_VAR}"
    return None


def _header_name(path: str) -> str | None:
    """Return the header name for a ``headers.<name>`` path (names may contain dots)."""
    if path.startswith(_HEADER_PREFIX):
        name = path[len(_HEADER_PREFIX) :]
        return name or None
    return None


def _is_allowed_secret_path(path: str) -> bool:
    return path in {"url", "body"} or _header_name(path) is not None


def normalize_secret_fields(config: Mapping[str, Any]) -> list[str]:
    raw = config.get(SECRET_FIELDS_KEY)
    if raw is None:
        return []
    if not isinstance(raw, list):
        raise ValueError("must be a list of field paths")
    out: list[str] = []
    seen: set[str] = set()
    for item in raw:
        if not isinstance(item, str) or not item.strip():
            raise ValueError("entries must be non-empty strings")
        path = item.strip()
        if not _is_allowed_secret_path(path):
            raise ValueError(f"unsupported secret field path: {path}")
        if path not in seen:
            out.append(path)
            seen.add(path)
    return out


def get_path(config: Mapping[str, Any], path: str) -> Any:
    header = _header_name(path)
    if header is not None:
        headers = config.get("headers")
        if not isinstance(headers, Mapping):
            return None
        return headers.get(header)
    current: Any = config
    for part in (part for part in path.split(".") if part):
        if not isinstance(current, Mapping) or part not in current:
            return None
        current = current[part]
    return current


def set_path(config: dict[str, Any], path: str, value: Any) -> None:
    header = _header_name(path)
    if header is not None:
        headers = config.get("headers")
        if not isinstance(headers, dict):
            headers = {}
            config["headers"] = headers
        headers[header] = value
        return
    parts = [part for part in path.split(".") if part]
    if not parts:
        return
    current: dict[str, Any] = config
    for part in parts[:-1]:
        child = current.get(part)
        if not isinstance(child, dict):
            child = {}
            current[part] = child
        current = child
    current[parts[-1]] = value


def secret_field_paths(config: Mapping[str, Any] | None) -> list[str]:
    """Return concrete secret-bearing paths: declared plus inferred header/ref paths.

    ``headers.*`` in the metadata expands to the header names actually present. Headers whose
    names are known credential headers — or whose values are references — are always included,
    so legacy rows are masked even before the migration adds metadata.
    """
    if not isinstance(config, Mapping):
        return []
    try:
        declared = normalize_secret_fields(config)
    except ValueError:
        declared = []

    paths: list[str] = []
    headers = config.get("headers")
    for path in declared:
        if path == f"{_HEADER_PREFIX}*":
            if isinstance(headers, Mapping):
                for key in headers:
                    if isinstance(key, str):
                        paths.append(f"{_HEADER_PREFIX}{key}")
            continue
        paths.append(path)

    if isinstance(headers, Mapping):
        for key, value in headers.items():
            if isinstance(key, str) and (is_secret_header_name(key) or is_secret_ref(value)):
                paths.append(f"{_HEADER_PREFIX}{key}")

    for path in ("url", "body"):
        if is_secret_ref(config.get(path)):
            paths.append(path)

    out: list[str] = []
    seen: set[str] = set()
    for path in paths:
        if path not in seen:
            out.append(path)
            seen.add(path)
    return out


def _iter_declared_secret_paths(config: Mapping[str, Any]) -> list[str]:
    """Backwards-compatible private alias used by masking helpers."""
    return secret_field_paths(config)


def validate_secret_fields(config: Mapping[str, Any]) -> dict[str, list[str]]:
    try:
        normalize_secret_fields(config)
    except ValueError as exc:
        return {SECRET_FIELDS_KEY: [str(exc)]}

    errors: dict[str, list[str]] = {}
    for path in secret_field_paths(config):
        value = get_path(config, path)
        if value is None:
            continue
        if not isinstance(value, str):
            errors[path] = ["secret field must be a string"]
            continue
        if is_secret_ref(value):
            ref_error = validate_secret_ref(value)
            if ref_error:
                errors[path] = [ref_error]
            continue
        # Ref-shaped values that are not valid `${env:...}` are rejected rather than silently
        # stored as a literal (they would be sent verbatim at execution time).
        if REF_LIKE_RE.fullmatch(value):
            errors[path] = ["must use ${env:UPPER_SNAKE_VAR}"]
            continue
        # Literal values are allowed at write time (including legacy migration/rotation cases)
        # but are never returned by normal reads.
    return errors


def mask_config(config: Mapping[str, Any] | None) -> dict[str, Any]:
    """Return a copy of config with secret-bearing fields masked for normal reads."""
    if not isinstance(config, Mapping):
        return {}
    masked = copy.deepcopy(dict(config))
    for path in secret_field_paths(masked):
        value = get_path(masked, path)
        if not isinstance(value, str):
            continue
        if is_secret_ref(value) or not value:
            # Keep references visible for round-trip/editing; a blank field is not a secret.
            continue
        set_path(masked, path, MASK)
    return masked


def has_legacy_literal_secrets(config: Mapping[str, Any] | None) -> bool:
    if not isinstance(config, Mapping):
        return False
    for path in secret_field_paths(config):
        value = get_path(config, path)
        if isinstance(value, str) and value and not is_secret_ref(value):
            return True
    return False


def restore_masked_values(posted: Mapping[str, Any], existing: Mapping[str, Any]) -> dict[str, Any]:
    """Copy ``posted`` and substitute ``<redacted>`` placeholders from ``existing``.

    A masked read may be round-tripped unchanged through PATCH or a form POST. For declared
    secret paths, a submitted ``<redacted>`` means "unchanged"; the stored value is restored.
    """
    restored = copy.deepcopy(dict(posted))
    existing_paths = secret_field_paths(existing)
    for path in [*existing_paths, *secret_field_paths(restored)]:
        if get_path(restored, path) != MASK:
            continue
        old = get_path(existing, path)
        if isinstance(old, str):
            set_path(restored, path, old)
    return restored


def with_secret_fields(
    config: Mapping[str, Any], *, existing: Mapping[str, Any] | None = None
) -> dict[str, Any]:
    """Return a write-ready config with freshly computed ``__secretFields`` metadata."""
    prepared = restore_masked_values(config, existing or {})
    # A declared path that names nothing is stale intent; do not persist it.
    paths = [path for path in secret_field_paths(prepared) if get_path(prepared, path) is not None]
    if paths:
        prepared[SECRET_FIELDS_KEY] = paths
    else:
        prepared.pop(SECRET_FIELDS_KEY, None)
    return prepared


def resolve_secret_value(value: str, *, field_name: str) -> str:
    name = parse_secret_ref(value)
    if name is None:
        if REF_LIKE_RE.fullmatch(value):
            raise ActionError(f"secret reference for {field_name} is invalid")
        return value
    resolved = os.environ.get(name)
    if resolved is None:
        raise ActionError(f"secret reference for {field_name} is not configured")
    return resolved


def resolve_config_secrets(config: Mapping[str, Any] | None) -> dict[str, Any]:
    """Resolve secret refs in a config copy; fail closed on missing/invalid refs."""
    if not isinstance(config, Mapping):
        return {}
    resolved = copy.deepcopy(dict(config))
    for path in secret_field_paths(resolved):
        value = get_path(resolved, path)
        if not isinstance(value, str):
            continue
        if is_secret_ref(value):
            if validate_secret_ref(value):
                raise ActionError(f"secret reference for {path} is invalid")
            set_path(resolved, path, resolve_secret_value(value, field_name=path))
        elif REF_LIKE_RE.fullmatch(value):
            raise ActionError(f"secret reference for {path} is invalid")
    # Never pass metadata to executors.
    resolved.pop(SECRET_FIELDS_KEY, None)
    return resolved


def redact_secrets(text: str, secrets: list[str]) -> str:
    redacted = text
    for secret in secrets:
        if secret:
            redacted = redacted.replace(secret, "<redacted-secret>")
    return redacted


def collect_resolved_secrets(config: Mapping[str, Any] | None) -> list[str]:
    """Collect resolved secret values for redaction only (never log/return)."""
    secrets: list[str] = []
    if not isinstance(config, Mapping):
        return secrets
    for path in secret_field_paths(config):
        value = get_path(config, path)
        if isinstance(value, str) and is_secret_ref(value):
            name = parse_secret_ref(value)
            if name:
                resolved = os.environ.get(name)
                if resolved:
                    secrets.append(resolved)
    # Longest first avoids partial replacement collisions.
    return sorted(set(secrets), key=len, reverse=True)
