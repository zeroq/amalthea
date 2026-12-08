"""Behaviour-mutation helper — the non-schema half of R11.

``_mutation.py`` proves a *schema* mutation landed by reading the live DDL back. This module does
the same for in-process attributes: it patches a dotted target, asserts the patch actually took,
runs the guard body, and restores — raising loudly if any step did not happen.

Why a helper at all
-------------------
Round 3 of the schema gate (``test_mutation_standard.py`` H3-3) showed that a guard which *mentions*
a mutation without performing a verifiable one can satisfy a text check. The same failure is
possible for behaviour: ``monkeypatch.setattr`` succeeds, the guard asserts nothing about the
patch, and the "failed" consequence is attributed to the mutation without evidence. This helper
makes the patch itself self-verifying, exactly like ``schema_mutation`` does for DDL.

Supported targets
-----------------
``target`` is a dotted path whose *longest importable prefix* is a module. The rest is walked as
attributes, so both of these work::

    observables.rehash.rehash_for_type              # module-level function
    ingest.pipeline.Alert.objects.get_or_create     # manager method on a model class

Restoration deletes the shadowing attribute when it was inherited (a manager method, for example),
so the class lookup is restored rather than replaced with a bound-method copy.
"""

from __future__ import annotations

import importlib
from collections.abc import Iterator
from contextlib import contextmanager

__all__ = ["behaviour_mutation"]


def _resolve(target: str) -> tuple[object, str]:
    """Return ``(parent, last_attr)`` for a dotted ``target``.

    Tries the longest importable module prefix first, then walks the remaining attributes. A typo
    or a non-existent attribute raises ``AssertionError`` rather than silently no-opping.
    """
    parts = target.split(".")
    if len(parts) < 2:
        raise AssertionError(f"MUTATION DID NOT LAND: target {target!r} is not a dotted path.")

    for split in range(len(parts) - 1, 0, -1):
        try:
            parent: object = importlib.import_module(".".join(parts[:split]))
        except ImportError:
            continue
        try:
            for attr in parts[split:-1]:
                parent = getattr(parent, attr)
        except AttributeError as exc:
            raise AssertionError(
                f"MUTATION DID NOT LAND: target {target!r} has no attribute in its path ({exc})."
            ) from exc
        return parent, parts[-1]

    raise AssertionError(
        f"MUTATION DID NOT LAND: target {target!r} has no importable module prefix."
    )


@contextmanager
def behaviour_mutation(target: str, replacement: object) -> Iterator[None]:
    """Patch ``target`` and refuse to pass unless the patch landed and was restored.

    1. Resolve the target; a missing attribute is an error, never a no-op.
    2. Remember the original and whether it lived in ``parent.__dict__``.
    3. Set the replacement and assert ``getattr(parent, name) is replacement``.
    4. Run the guard body.
    5. Restore (``delattr`` when the original was inherited) and assert the restoration.
    """
    parent, name = _resolve(target)

    if not hasattr(parent, name):
        raise AssertionError(f"MUTATION DID NOT LAND: target {target!r} does not exist.")

    original = getattr(parent, name)
    had_local = name in getattr(parent, "__dict__", {})

    setattr(parent, name, replacement)
    if getattr(parent, name) is not replacement:
        raise AssertionError(
            f"MUTATION DID NOT LAND: setting {target!r} to {replacement!r} did not take."
        )

    try:
        yield
    finally:
        if had_local:
            setattr(parent, name, original)
            if getattr(parent, name) is not original:
                raise AssertionError(f"MUTATION DID NOT RESTORE: {target!r} keeps the patch.")
        else:
            try:
                delattr(parent, name)
            except AttributeError:
                setattr(parent, name, original)
            if name in getattr(parent, "__dict__", {}):
                raise AssertionError(
                    f"MUTATION DID NOT RESTORE: {target!r} still shadows the inherited attribute."
                )
