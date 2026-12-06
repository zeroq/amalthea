"""Playbook secret references: migration 0009 (M3 T3.5).

This migration is intentionally conservative and self-contained (migration code must not evolve
with application code):

* Header values whose names are credential-like are marked as secret fields.
* Values matching a high-confidence provider token/private-key shape are marked as secret fields.
* A literal is replaced with ``${env:NAME}`` only when exactly one environment variable's value
  equals it (an in-memory comparison). Otherwise the literal stays, marked, so the operator can
  rotate it — normal reads render ``<redacted>`` and a rotation warning.
* Nothing here logs, prints, or writes a value. The reverse operation is a no-op: rotation cannot
  be undone by a downgrade.

Operators must provision the referenced environment variables before deploying this migration.
"""

from __future__ import annotations

import os
import re

from django.db import migrations

REF_RE = re.compile(r"^\$\{env:([A-Z][A-Z0-9_]*)\}$")
ENV_NAME_RE = re.compile(r"^[A-Z][A-Z0-9_]*$")
SECRET_FIELDS_KEY = "__secretFields"  # noqa: S105 — metadata key, not a credential

SECRET_HEADER_NAMES = frozenset(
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
SECRET_HEADER_SUFFIXES = ("-token", "-secret", "-api-key", "-apikey", "-password")

# High-confidence provider credential shapes. Generic ambiguous strings are never guessed.
_PROVIDER_PATTERNS = (
    re.compile(r"gh[pousr]_[A-Za-z0-9]{20,}"),
    re.compile(r"github_pat_[A-Za-z0-9_]{20,}"),
    re.compile(r"xox[baprs]-[A-Za-z0-9-]{10,}"),
    re.compile(r"(?:AKIA|ASIA)[0-9A-Z]{16}"),
    re.compile(r"sk-[A-Za-z0-9_-]{20,}"),
    re.compile(r"AIza[0-9A-Za-z_-]{35}"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    re.compile(r"eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}"),
)


def _is_secret_header(name: object) -> bool:
    if not isinstance(name, str):
        return False
    key = name.strip().lower()
    return key in SECRET_HEADER_NAMES or key.endswith(SECRET_HEADER_SUFFIXES)


def _contains_provider_token(value: object) -> bool:
    if not isinstance(value, str):
        return False
    return any(pattern.search(value) for pattern in _PROVIDER_PATTERNS)


def _env_by_value() -> dict[str, str]:
    """Map value -> env name, keeping only unambiguous UPPER_SNAKE matches.

    Only values long enough to be credentials participate, so incidental short env values
    (``GET``, ``on``) cannot be mistaken for secrets. Never logged.
    """
    found: dict[str, str] = {}
    ambiguous: set[str] = set()
    for name, value in os.environ.items():
        if not ENV_NAME_RE.fullmatch(name) or len(value) < 8:
            continue
        if value in found:
            ambiguous.add(value)
        else:
            found[value] = name
    for value in ambiguous:
        found.pop(value, None)
    return found


def _secret_paths(config: dict) -> list[str]:
    headers = config.get("headers")
    if not isinstance(headers, dict):
        return []
    paths: list[str] = []
    for key, value in headers.items():
        if not isinstance(key, str):
            continue
        is_ref = isinstance(value, str) and REF_RE.fullmatch(value) is not None
        if _is_secret_header(key) or is_ref or _contains_provider_token(value):
            paths.append(f"headers.{key}")
    return paths


def _mark_and_convert(apps, schema_editor):
    Playbook = apps.get_model("automation", "Playbook")
    env_by_value = _env_by_value()

    for playbook in Playbook.objects.only("id", "config").iterator():
        config = playbook.config
        if not isinstance(config, dict) or config.get("action") != "http":
            continue

        secret_paths = _secret_paths(config)
        for field in ("url", "body"):
            value = config.get(field)
            if _contains_provider_token(value):
                secret_paths.append(field)

        # Keep already-declared paths as well.
        declared = config.get(SECRET_FIELDS_KEY)
        if isinstance(declared, list):
            secret_paths.extend(
                path
                for path in declared
                if isinstance(path, str) and path not in {"headers.*"}
            )

        if not secret_paths:
            continue

        headers = config.get("headers")
        if isinstance(headers, dict):
            for key, value in list(headers.items()):
                if not isinstance(key, str) or not isinstance(value, str):
                    continue
                path = f"headers.{key}"
                if path not in secret_paths or REF_RE.fullmatch(value):
                    continue
                env_name = env_by_value.get(value)
                if env_name:
                    headers[key] = f"${{env:{env_name}}}"

        for field in ("url", "body"):
            if field not in secret_paths:
                continue
            value = config.get(field)
            if not isinstance(value, str) or REF_RE.fullmatch(value):
                continue
            env_name = env_by_value.get(value)
            if env_name:
                config[field] = f"${{env:{env_name}}}"

        deduped: list[str] = []
        seen: set[str] = set()
        for path in secret_paths:
            if path not in seen:
                deduped.append(path)
                seen.add(path)
        config[SECRET_FIELDS_KEY] = deduped
        Playbook.objects.filter(pk=playbook.pk).update(config=config)


class Migration(migrations.Migration):
    dependencies = [
        ("automation", "0008_playbook_tenant_scope"),
    ]

    operations = [
        migrations.RunPython(_mark_and_convert, reverse_code=migrations.RunPython.noop),
    ]
