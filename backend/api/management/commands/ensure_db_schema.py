"""Create the configured PostgreSQL schema before running migrations when DB_SCHEMA is set."""
import os
import re
from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = "Ensure the PostgreSQL schema specified by DB_SCHEMA exists."

    def handle(self, *args, **options):
        database_url = os.environ.get("DATABASE_URL", "").strip()
        schema = os.environ.get("DB_SCHEMA", "").strip()
        if not database_url or not schema:
            return
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", schema):
            raise CommandError("DB_SCHEMA must be a valid SQL identifier.")
        import psycopg

        with psycopg.connect(database_url, autocommit=True) as conn:
            with conn.cursor() as cur:
                cur.execute(f'CREATE SCHEMA IF NOT EXISTS "{schema}"')
        self.stdout.write(self.style.SUCCESS(f"Ensured schema '{schema}' exists."))
