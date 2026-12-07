"""SSDEEP-compatible fuzzy hashing for alert payloads.

This module provides canonicalization and SSDEEP hashing of alert payloads
to enable fuzzy similarity comparison between alerts. The hash is computed
once at ingest and stored on the Alert model for later comparison.

Uses `ppdeep` — a pure-Python SSDEEP-compatible implementation.
"""

from __future__ import annotations

import json
import re
from typing import Any

from django.conf import settings

try:
    import ppdeep  # type: ignore[import-untyped]
except ImportError:  # pragma: no cover — guarded by requirements
    ppdeep = None


#: Volatile keys that are dropped during canonicalization.
#: Comparison is case-insensitive (key.casefold()).
#: These are fields that change on every event but don't change the event's
#: semantic identity (timestamps, IDs, process-specific values, etc.).
VOLATILE_KEYS: frozenset[str] = frozenset(
    {
        "id",
        "uuid",
        "date",
        "timestamp",
        "time",
        "@timestamp",
        "created",
        "createdat",
        "updatedat",
        "starttime",
        "endtime",
        "eventid",
        "event_id",
        "requestid",
        "request_id",
        "traceid",
        "trace_id",
        "pid",
        "processid",
        "process_id",
        "ingestiontime",
        "ingestedat",
        "hash",
        "signature",
        "sourceref",
        "source_ref",
    }
)

#: Narrow scalar-value patterns for FIND-06. These catch vendor noise that does not
#: have a recognised key name without treating arbitrary numeric fields as volatile.
_VOLATILE_VALUE_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$", re.IGNORECASE),
    re.compile(
        r"^\d{4}-\d{2}-\d{2}"
        r"(?:[T ]\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:?\d{2})?)?$",
        re.IGNORECASE,
    ),
    re.compile(r"^\d{10,13}$"),
)


def _normalize_key(key: str) -> str:
    """Normalize a JSON key for volatile-key comparison."""
    return key.strip().casefold().lstrip("_").replace("-", "_")


def _active_volatile_keys() -> frozenset[str]:
    """Return the built-in volatile keys plus operator-configured extras."""
    extra = getattr(settings, "ALERT_FUZZY_EXTRA_VOLATILE_KEYS", ())
    if isinstance(extra, str):  # tolerate raw env-style comma-separated overrides in tests
        extra = extra.split(",")
    return frozenset(VOLATILE_KEYS) | {
        _normalize_key(str(key)) for key in extra if str(key).strip()
    }


def _is_volatile_scalar(value: Any) -> bool:
    """Return True for scalar strings that look like per-event identifiers/timestamps."""
    if not isinstance(value, str):
        return False
    stripped = value.strip()
    return any(pattern.fullmatch(stripped) for pattern in _VOLATILE_VALUE_PATTERNS)


def _is_scalar(value: Any) -> bool:
    """Return True if value is a JSON scalar (not a container)."""
    return not isinstance(value, (dict, list, tuple))


_PATH_SEGMENT_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_-]*")


def _child_path(path: str, key: str) -> str:
    """JSONPath-like child path for a dict key."""
    if _PATH_SEGMENT_RE.fullmatch(key):
        return f"{path}.{key}"
    escaped = key.replace("\\", "\\\\").replace("'", "\\'")
    return f"{path}['{escaped}']"


def _list_item_path(path: str) -> str:
    return f"{path}[*]"


def _tokenize_path(path: str) -> list[str] | None:
    """Tokenize a limited JSONPath subset (`$`, `.name`, `['name']`, `[*]`, `.*`).

    Returns None for unsupported syntax so callers can fail closed (no match).
    """
    if not isinstance(path, str) or not path.startswith("$"):
        return None
    tokens: list[str] = ["$"]
    i = 1
    while i < len(path):
        ch = path[i]
        if ch == ".":
            i += 1
            if i < len(path) and path[i] == "*":
                tokens.append("*")
                i += 1
                continue
            m = _PATH_SEGMENT_RE.match(path, i)
            if not m:
                return None
            tokens.append(m.group(0))
            i = m.end()
            continue
        if ch == "[":
            if path.startswith("[*]", i):
                tokens.append("[*]")
                i += 3
                continue
            m = re.match(r"\['((?:\\\\.|[^'\\\\])*)'\]", path[i:])
            if not m:
                return None
            raw = m.group(1)
            try:
                tokens.append(bytes(raw, "utf-8").decode("unicode_escape"))
            except Exception:
                tokens.append(raw.replace("\\'", "'").replace("\\\\", "\\"))
            i += len(m.group(0))
            continue
        return None
    return tokens


def is_supported_preserve_path(path: str) -> bool:
    """Whether `path` uses the limited JSONPath subset accepted by preserve rules.

    Public so save-time validation (ingest.mapping.config) rejects a path the
    hasher would silently ignore, instead of letting it match nothing forever.
    """
    return isinstance(path, str) and _tokenize_path(path.strip()) is not None


def _compile_preserve_paths(paths: Any) -> tuple[tuple[str, ...], ...]:
    """Compile preserve-scalar-list path rules into token tuples.

    Invalid entries are ignored here (validation is the save-time guard); ignored
    entries fail closed by never matching.
    """
    if not paths:
        return ()
    compiled: list[tuple[str, ...]] = []
    for raw in paths:
        if not isinstance(raw, str) or not raw.strip():
            continue
        tokens = _tokenize_path(raw.strip())
        if tokens is None:
            continue
        compiled.append(tuple(tokens))
    return tuple(compiled)


def _path_matches(path: str, compiled_patterns: tuple[tuple[str, ...], ...]) -> bool:
    if not compiled_patterns:
        return False
    tokens = _tokenize_path(path)
    if tokens is None:
        return False
    for pattern in compiled_patterns:
        if len(pattern) != len(tokens):
            continue
        ok = True
        for pat, tok in zip(pattern, tokens, strict=True):
            if pat == "*":
                if tok == "[*]":
                    ok = False
                    break
                continue
            if pat != tok:
                ok = False
                break
        if ok:
            return True
    return False


def preserve_scalar_list_paths_from_config(mapping_config: Any) -> tuple[str, ...]:
    """Read per-source scalar-list preservation rules from a mapping config.

    12.12-sort-config (decision b): per-JSON-path rules, configured on the
    ingestion source mapping config. Default is empty => current behavior
    (sort scalar lists). Only ingestion-source alerts use this.
    """
    if not isinstance(mapping_config, dict):
        return ()
    canon = mapping_config.get("canonicalization")
    if not isinstance(canon, dict):
        return ()
    raw = canon.get("preserve_scalar_list_paths")
    if not isinstance(raw, list):
        return ()
    out: list[str] = []
    for item in raw:
        if isinstance(item, str) and item.strip() and item.strip().startswith("$"):
            out.append(item.strip())
    return tuple(out)


def _canonicalize(
    obj: Any,
    *,
    volatile_keys: frozenset[str],
    drop_value_patterns: bool,
    path: str = "$",
    preserve_paths: tuple[tuple[str, ...], ...] = (),
) -> Any:
    """Recursively canonicalize a JSON-serializable object.

    - Drops keys whose normalized name is volatile (built-in or configured)
    - Optionally drops scalar string values matching UUID/timestamp/epoch patterns
    - Sorts dict keys
    - Sorts lists whose elements are ALL scalars (documented trade-off: FIND-12),
      unless the list path matches a per-source preserve rule (12.12-sort-config)
    - Recurses into lists of containers (dicts), preserving order after
      canonicalizing each element
    """
    if isinstance(obj, dict):
        result: dict[str, Any] = {}
        for key, value in obj.items():
            # Mongo-style `_id` canonicalises to `id` (without keeping the wire literal here).
            if _normalize_key(key) in volatile_keys:
                continue
            if drop_value_patterns and _is_volatile_scalar(value):
                continue
            result[key] = _canonicalize(
                value,
                volatile_keys=volatile_keys,
                drop_value_patterns=drop_value_patterns,
                path=_child_path(path, str(key)),
                preserve_paths=preserve_paths,
            )
        # Sort keys for deterministic output
        return {k: result[k] for k in sorted(result.keys())}
    elif isinstance(obj, (list, tuple)):
        item_path = _list_item_path(path)
        canonicalized = [
            _canonicalize(
                item,
                volatile_keys=volatile_keys,
                drop_value_patterns=drop_value_patterns,
                path=item_path,
                preserve_paths=preserve_paths,
            )
            for item in obj
        ]
        # Sort only if all elements are scalars (default), unless this path is preserved.
        if all(_is_scalar(item) for item in canonicalized) and not _path_matches(
            path, preserve_paths
        ):
            try:
                return sorted(canonicalized)
            except TypeError:
                # Mixed types that can't be sorted — preserve order
                return canonicalized
        return canonicalized
    return obj


def canonicalize_payload(payload: Any, *, preserve_scalar_list_paths: Any = ()) -> str:
    """Canonicalize a payload and serialize to deterministic JSON string.

    Args:
        payload: Any JSON-serializable object (typically a dict from raw_payload).
        preserve_scalar_list_paths: JSONPath-like paths of scalar lists whose
            original order must be preserved (12.12-sort-config, per ingestion source).

    Returns:
        Deterministic JSON string with sorted keys, no whitespace, volatile
        keys/values removed, and scalar lists sorted (unless preserved by path).
    """
    canonical = _canonicalize(
        payload,
        volatile_keys=_active_volatile_keys(),
        drop_value_patterns=bool(getattr(settings, "ALERT_FUZZY_VOLATILE_VALUE_PATTERNS", True)),
        preserve_paths=_compile_preserve_paths(preserve_scalar_list_paths),
    )
    return json.dumps(
        canonical,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )


def _check_bounds(payload: Any) -> bool:
    """Check if payload is within configured size/depth bounds.

    Returns:
        True if within bounds, False if oversize/overdeep.
    """
    max_body = getattr(settings, "WEBHOOK_MAX_BODY_SIZE", 5 * 1024 * 1024)
    max_depth = getattr(settings, "WEBHOOK_MAX_DEPTH", 30)

    # Approximate size check (same as ingest path)
    payload_size = len(str(payload))
    if payload_size > max_body:
        return False

    # Depth check — iterative (no recursion on attacker-controlled structures).
    if _max_json_depth(payload) > max_depth:
        return False

    return True


def _max_json_depth(obj: Any) -> int:
    """Return the maximum nesting depth of a JSON-like structure, iteratively.

    Uses an explicit stack so a pathologically deep payload cannot exhaust the
    Python recursion limit before the caller's depth bound is enforced (FIND-02).
    """
    max_depth = 0
    stack: list[tuple[Any, int]] = [(obj, 0)]
    while stack:
        node, depth = stack.pop()
        if depth > max_depth:
            max_depth = depth
        if isinstance(node, dict):
            for value in node.values():
                stack.append((value, depth + 1))
        elif isinstance(node, (list, tuple)):
            for value in node:
                stack.append((value, depth + 1))
    return max_depth


def compute_payload_ssdeep(
    summary: str, payload: Any, *, preserve_scalar_list_paths: Any = ()
) -> str:
    """Compute an SSDEEP-compatible hash of the canonicalized alert content.

    The hash is computed from: summary + canonicalized payload.
    Title is intentionally excluded because SIEM/EDR titles commonly embed
    per-event tokens (timestamps, IDs) that make the 80-threshold fragile.
    Measured: same title + volatile-only payload diff → score 100; title with
    a timestamp → 33; title with an ID → 22; different title + identical
    payload → 22. See PLAN-2026-10-20-alert-fuzzy-similarity.md Decision (A).

    The text handed to ppdeep is truncated at ``ALERT_FUZZY_MAX_TEXT_SIZE`` characters;
    a non-positive limit disables hashing entirely. Returns empty string on any failure
    (oversize, overdeep, exception, missing ppdeep).

    Args:
        summary: Alert summary.
        payload: Raw payload dict (from alert.raw_payload).
        preserve_scalar_list_paths: JSONPath-like paths of scalar lists whose
            original order must be preserved (per-source 12.12-sort-config).

    Returns:
        SSDEEP hash string, or "" if not computable.
    """
    if ppdeep is None:
        return ""

    max_text_size = int(getattr(settings, "ALERT_FUZZY_MAX_TEXT_SIZE", 256 * 1024))
    if max_text_size <= 0:
        return ""

    # Bound check
    if not _check_bounds(payload):
        return ""

    try:
        canonical_text = canonicalize_payload(
            payload, preserve_scalar_list_paths=preserve_scalar_list_paths
        )
        # Build the full text to hash: summary + canonical payload (title excluded)
        parts = []
        if summary:
            parts.append(summary)
        parts.append(canonical_text)
        full_text = "\n".join(parts)

        if not full_text.strip():
            return ""

        # FIND-03: ppdeep is O(n) over the input; cap the work independent of the
        # (larger) webhook body limit. Truncation is deterministic and never logged.
        return str(ppdeep.hash(full_text[:max_text_size]))
    except (Exception, RecursionError, MemoryError):
        # Never raise — empty hash means "not fuzzy-comparable"
        return ""
