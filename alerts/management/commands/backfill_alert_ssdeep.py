"""Management command to backfill SSDEEP hashes for existing alerts.

This command computes and stores the `payload_ssdeep` field for alerts that
don't have it populated yet. It is idempotent, batched, and supports dry-run
mode for safe execution.
"""

from __future__ import annotations

from typing import Any

from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError, CommandParser
from django.db.models import QuerySet

from alerts.hashing import compute_payload_ssdeep, preserve_scalar_list_paths_from_config
from alerts.models import Alert
from identity.models import Organisation
from ingest.models import IngestionSource


class Command(BaseCommand):
    """Backfill SSDEEP fuzzy hashes for alert payloads."""

    help = (
        "Compute and store payload_ssdeep for alerts missing the hash. "
        "With --force, a recomputation that yields no hash preserves the old hash unless "
        "--clear-on-failure is supplied."
    )

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument(
            "--batch-size",
            type=int,
            default=500,
            help="Number of alerts to process per batch (default: 500)",
        )
        parser.add_argument(
            "--org",
            type=str,
            help="Organisation name or UUID to limit backfill to a single org",
        )
        parser.add_argument(
            "--source",
            type=str,
            help=(
                "IngestionSource slug (or UUID) to limit backfill. Only ingestion-source alerts "
                "are affected; use with --force after changing canonicalization.preserve_scalar_list_paths."
            ),
        )
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Compute hashes but do not write to database",
        )
        parser.add_argument(
            "--force",
            action="store_true",
            help="Recompute hashes for all alerts (including those already populated)",
        )
        parser.add_argument(
            "--clear-on-failure",
            action="store_true",
            help=(
                "With --force, blank an existing hash when recomputation yields no hash "
                "(default: preserve it)"
            ),
        )

    @staticmethod
    def _resolve_source(sources: QuerySet[IngestionSource], spec: str) -> IngestionSource:
        """Resolve `--source` by UUID first, then by slug (unique per org)."""
        try:
            return sources.get(pk=spec)
        except (IngestionSource.DoesNotExist, ValueError, ValidationError):
            pass
        matches = list(sources.filter(slug=spec)[:2])
        if not matches:
            raise CommandError(f"IngestionSource not found: {spec}")
        if len(matches) > 1:
            raise CommandError(
                f"IngestionSource slug {spec!r} is ambiguous across organisations; "
                "add --org to disambiguate"
            )
        return matches[0]

    def handle(self, *args: Any, **options: Any) -> None:
        batch_size = options["batch_size"]
        org_spec = options["org"]
        source_spec = options["source"]
        dry_run = options["dry_run"]
        force = options["force"]
        clear_on_failure = options["clear_on_failure"]

        if batch_size <= 0:
            raise CommandError("--batch-size must be a positive integer")

        # Build queryset
        qs = Alert.objects.all()

        if org_spec:
            try:
                org = Organisation.objects.get(name=org_spec)
            except Organisation.DoesNotExist:
                try:
                    org = Organisation.objects.get(pk=org_spec)
                except (Organisation.DoesNotExist, ValueError) as exc:
                    raise CommandError(f"Organisation not found: {org_spec}") from exc
            qs = qs.filter(owner_org=org)

        # Resolve --source (12.12-sort-config): a source-scoped run recomputes only
        # that feed's alerts with that feed's canonicalization rules, which is the
        # documented recovery path after editing preserve_scalar_list_paths.
        source = None
        if source_spec:
            sources = IngestionSource.objects.all()
            if org_spec:
                sources = sources.filter(organisation=org)
            source = self._resolve_source(sources, source_spec)
            qs = qs.filter(ingestion_source=source)

        if not force:
            qs = qs.filter(payload_ssdeep="")

        # If no source is pinned, alerts from different feeds need their own
        # preservation rules. Join the FK and cache by source id to stay one query.
        if source is None:
            qs = qs.select_related("ingestion_source")

        # Order by PK for consistent iteration
        qs = qs.order_by("pk")

        total = qs.count()
        self.stdout.write(f"Total alerts to process: {total}")

        if total == 0:
            self.stdout.write(self.style.SUCCESS("Nothing to do."))
            return

        if dry_run:
            self.stdout.write(self.style.WARNING("DRY RUN — no changes will be written"))

        processed = 0
        updated = 0
        skipped = 0
        cleared = 0

        # Preserve-path lookup. Pinned source: compute once. Otherwise cache per
        # source id so a mixed run does not refetch or reparse each config.
        pinned_preserve = (
            preserve_scalar_list_paths_from_config(source.mapping_config)
            if source is not None
            else ()
        )
        preserve_cache: dict[Any, tuple[str, ...]] = {}

        def preserve_for(alert: Alert) -> tuple[str, ...]:
            if source is not None:
                return pinned_preserve
            feed = alert.ingestion_source
            if feed is None:
                return ()
            cached = preserve_cache.get(feed.pk)
            if cached is None:
                cached = preserve_scalar_list_paths_from_config(feed.mapping_config)
                preserve_cache[feed.pk] = cached
            return cached

        # Use iterator to avoid loading all objects into memory
        for alert in qs.iterator(chunk_size=batch_size):
            processed += 1

            # Compute hash
            summary = alert.summary or ""
            payload = alert.raw_payload or {}
            new_hash = compute_payload_ssdeep(
                summary, payload, preserve_scalar_list_paths=preserve_for(alert)
            )

            if new_hash:
                if alert.payload_ssdeep != new_hash:
                    alert.payload_ssdeep = new_hash
                    if not dry_run:
                        alert.save(update_fields=["payload_ssdeep", "updated_at"])
                    updated += 1
                else:
                    skipped += 1
            else:
                # Hash could not be computed (empty, oversize, exception). The historical
                # behavior preserves any existing hash; explicit opt-in clears it.
                if force and clear_on_failure and alert.payload_ssdeep:
                    alert.payload_ssdeep = ""
                    if not dry_run:
                        alert.save(update_fields=["payload_ssdeep", "updated_at"])
                    cleared += 1
                else:
                    skipped += 1

            # Progress reporting
            if processed % batch_size == 0 or processed == total:
                self.stdout.write(
                    f"  Processed {processed}/{total} — updated: {updated}, "
                    f"cleared: {cleared}, skipped: {skipped}"
                )

        # Bulk update would be more efficient but we need to compute per-row
        # For large datasets, we could collect and bulk_update, but individual
        # saves with update_fields are acceptable for this one-time backfill.

        self.stdout.write(self.style.SUCCESS("Backfill complete."))
        self.stdout.write(f"  Processed: {processed}")
        self.stdout.write(f"  Updated:   {updated}")
        self.stdout.write(f"  Cleared:   {cleared}")
        self.stdout.write(f"  Skipped:   {skipped}")
