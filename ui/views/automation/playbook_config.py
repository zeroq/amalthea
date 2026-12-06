"""Playbook configuration parsing helpers for the automation UI."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from automation.playbooks import HTTP_METHODS
from automation.scripts_loader import discover_scripts, script_names

from ..common import MAX_HEADERS


def _posted_list(post: Any, name: str) -> list[str]:
    """Read a hidden comma-separated list of field paths; absent/empty is ``[]``.

    Commas cannot appear in HTTP header names or in ``url``/``body`` paths, so this is lossless
    for the values accepted by ``normalize_secret_fields``.
    """
    raw = post.get(name)
    if not raw:
        return []
    if not isinstance(raw, str):
        raise ValueError(f"invalid {name}")
    return [item.strip() for item in raw.split(",") if item.strip()]


def _parse_playbook_config(
    post: Any, existing_config: Mapping[str, Any] | None = None
) -> tuple[dict[str, Any] | None, str | None]:
    """Parse and validate playbook action config from POST data.

    Returns (config_dict, error_message). If error_message is not None, config_dict is None.
    Mirrors the validation logic from playbook_create/playbook_detail so a GET→POST round-trip
    produces an identical config (including header order).

    ``existing_config`` is supplied on edit so a masked form round-trips safely: a secret field
    submitted empty (or as the mask) is restored rather than overwritten.
    """
    from automation.playbooks import MAX_TIMEOUT_SECONDS
    from automation.secret_refs import (
        MASK,
        SECRET_FIELDS_KEY,
        get_path,
        normalize_secret_fields,
        validate_secret_fields,
        with_secret_fields,
    )

    existing = existing_config or {}
    try:
        posted_secret_fields = _posted_list(post, "secret_fields")
        masked_fields = set(_posted_list(post, "masked_fields"))
    except ValueError as exc:
        return None, f"Invalid secret metadata: {exc}."
    try:
        normalize_secret_fields({SECRET_FIELDS_KEY: posted_secret_fields})
    except ValueError as exc:
        return None, f"Invalid secret metadata: {exc}."

    action = (post.get("action") or "").lower()
    if action not in ("http", "python"):
        return None, "Action must be 'http' or 'python'."

    config: dict[str, Any] = {"action": action}

    if action == "http":
        url = (post.get("url") or "").strip()
        if url == MASK or (not url and "url" in masked_fields):
            old_url = get_path(existing, "url")
            if isinstance(old_url, str):
                url = old_url
        if not url:
            return None, "URL is required for HTTP actions."
        config["url"] = url

        method = (post.get("http_method") or "GET").upper()
        if method not in HTTP_METHODS:
            return None, "Invalid HTTP method."
        config["method"] = method

        timeout = post.get("timeout_seconds")
        if timeout:
            try:
                timeout_val = float(timeout)
                if timeout_val <= 0 or timeout_val > MAX_TIMEOUT_SECONDS:
                    raise ValueError
                config["timeoutSeconds"] = timeout_val
            except ValueError:
                return None, f"Timeout must be a positive number <= {MAX_TIMEOUT_SECONDS}."

        # Headers: preserve order by iterating header_key_<i> in index order
        headers = {}
        header_count = post.get("header_count")
        try:
            max_idx = int(header_count) if header_count else 4
        except (TypeError, ValueError):
            max_idx = 4
        # Bound the loop: header_count is attacker-controlled and drives a CPU-bound range(),
        # so an unbounded value is an authenticated DoS. Reject rather than silently clamp.
        if not 0 <= max_idx <= MAX_HEADERS:
            return None, f"Too many headers (max {MAX_HEADERS})."
        for i in range(max_idx):
            key_field = f"header_key_{i}"
            val_field = f"header_val_{i}"
            key = post.get(key_field)
            if not key:
                continue
            value = post.get(val_field, "")
            path = f"headers.{key}"
            if value == MASK or (not value and path in masked_fields):
                old = get_path(existing, path)
                if isinstance(old, str):
                    value = old
            headers[key] = value
        if headers:
            config["headers"] = headers

        body = post.get("http_body")
        if body == MASK or (not body and "body" in masked_fields):
            old_body = get_path(existing, "body")
            if isinstance(old_body, str):
                body = old_body
        if body:
            config["body"] = body

    else:  # python
        action_path = (post.get("action_path") or "").strip()
        if not action_path:
            return None, "Action path is required for Python actions."
        known_scripts = script_names()
        if action_path not in known_scripts:
            return (
                None,
                f"Unknown script. Discovered: {', '.join(sorted(known_scripts))}",
            )
        config["action_path"] = action_path

    # Preserve explicit declarations, then let inference add credential-named headers/refs and
    # restore any remaining masked placeholders from the stored config.
    if posted_secret_fields:
        config[SECRET_FIELDS_KEY] = posted_secret_fields
    prepared = with_secret_fields(config, existing=existing)

    ref_errors = validate_secret_fields(prepared)
    if ref_errors:
        messages = [msg for msgs in ref_errors.values() for msg in msgs]
        if any("invalid" in msg or "must use" in msg for msg in messages):
            return None, "Invalid secret reference: use ${env:UPPER_SNAKE_VAR}."
        return None, "Invalid secret field configuration."

    # A metadata path that names nothing is noise; drop it rather than persist stale intent.
    declared = prepared.get(SECRET_FIELDS_KEY)
    if isinstance(declared, list):
        kept = [path for path in declared if get_path(prepared, path) is not None]
        if kept:
            prepared[SECRET_FIELDS_KEY] = kept
        else:
            prepared.pop(SECRET_FIELDS_KEY, None)
    return prepared, None


def _get_script_source(script_name: str) -> str | None:
    """Safely retrieve the source code of a discovered script for read-only display.

    Returns the source as a string, or None if the script is not found or has a load error.
    Never executes the script; uses inspect.getsource on the loaded module.
    """
    import inspect

    scripts = discover_scripts()
    info = scripts.get(script_name)
    if info is None or info.load_error is not None or info.run is None:
        return None
    try:
        return inspect.getsource(info.run)
    except (OSError, TypeError):
        # Could be a built-in function or source not available
        return None
