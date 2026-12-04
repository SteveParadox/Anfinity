"""Read-only database release gate: python -m app.production_preflight."""
from __future__ import annotations

import json

from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import inspect, text


def schema_gaps(connection, metadata) -> list[str]:
    inspector = inspect(connection)
    tables = set(inspector.get_table_names())
    gaps = []
    for table in metadata.sorted_tables:
        if table.name not in tables:
            gaps.append(f"missing table: {table.name}")
            continue
        columns = {column["name"] for column in inspector.get_columns(table.name)}
        gaps.extend(
            f"missing column: {table.name}.{column.name}"
            for column in table.columns if column.name not in columns
        )
    return gaps


def main() -> int:
    # Import lazily so unit tests do not initialize application engines.
    from pathlib import Path
    from app.database.models import Base
    from app.database.session import sync_engine

    root = Path(__file__).resolve().parents[1]
    config = Config(str(root / "alembic.ini"))
    config.set_main_option("script_location", str(root / "app/database/migrations"))
    heads = set(ScriptDirectory.from_config(config).get_heads())
    try:
        with sync_engine.connect() as connection:
            gaps = schema_gaps(connection, Base.metadata)
            if inspect(connection).has_table("alembic_version"):
                revisions = set(connection.execute(text("SELECT version_num FROM alembic_version")).scalars())
            else:
                revisions = set()
            if revisions != heads:
                gaps.append("database migration revision does not match release head")
        print(json.dumps({"ready": not gaps, "schema_blockers": gaps}, indent=2))
        return 1 if gaps else 0
    except Exception as exc:
        # URLs, SQL parameters, and credentials must not appear in this report.
        print(json.dumps({"ready": False, "error_type": type(exc).__name__}))
        return 1
    finally:
        sync_engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
