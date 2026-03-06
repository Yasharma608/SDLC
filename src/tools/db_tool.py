import subprocess
from pathlib import Path

from langchain_core.tools import tool
from loguru import logger
from sqlalchemy import create_engine, inspect, text

from config.settings import settings


def _engine():
    if not settings.db_url:
        raise ValueError("DB_URL is not configured in settings.")
    return create_engine(settings.db_url)


@tool
def get_schema_info(placeholder: str = "") -> dict:
    """Return a summary of all tables and their columns in the current database."""
    try:
        engine = _engine()
        inspector = inspect(engine)
        schema = {}
        for table_name in inspector.get_table_names():
            columns = inspector.get_columns(table_name)
            schema[table_name] = [
                {"name": col["name"], "type": str(col["type"])}
                for col in columns
            ]
        logger.info(f"Fetched schema: {len(schema)} tables")
        return schema
    except Exception as e:
        logger.error(f"get_schema_info failed: {e}")
        raise


@tool
def run_migration(description: str) -> dict:
    """
    Auto-generate and apply an Alembic migration with the given description.
    Requires Alembic to be configured in the target repo (alembic.ini must exist).
    """
    try:
        repo_path = settings.git_repo_path
        alembic_ini = Path(repo_path) / "alembic.ini"
        if not alembic_ini.exists():
            raise FileNotFoundError(f"alembic.ini not found at {repo_path}")

        # Generate migration
        gen = subprocess.run(
            f'alembic revision --autogenerate -m "{description}"',
            shell=True,
            cwd=repo_path,
            capture_output=True,
            text=True,
        )
        if gen.returncode != 0:
            raise RuntimeError(f"Migration generation failed:\n{gen.stderr}")
        logger.info(f"Generated migration: {description}")

        # Apply migration
        upgrade = subprocess.run(
            "alembic upgrade head",
            shell=True,
            cwd=repo_path,
            capture_output=True,
            text=True,
        )
        if upgrade.returncode != 0:
            raise RuntimeError(f"Migration upgrade failed:\n{upgrade.stderr}")
        logger.info("Applied migration: alembic upgrade head")

        return {
            "description": description,
            "generate_output": gen.stdout,
            "upgrade_output": upgrade.stdout,
        }
    except Exception as e:
        logger.error(f"run_migration failed: {e}")
        raise


@tool
def execute_sql(sql: str) -> dict:
    """Execute a raw SQL statement and return the result rows (for SELECT) or row count (for DML)."""
    try:
        engine = _engine()
        with engine.connect() as conn:
            result = conn.execute(text(sql))
            conn.commit()
            try:
                rows = [dict(row._mapping) for row in result]
                logger.info(f"execute_sql returned {len(rows)} rows")
                return {"rows": rows, "count": len(rows)}
            except Exception:
                logger.info(f"execute_sql affected {result.rowcount} rows")
                return {"rows": [], "count": result.rowcount}
    except Exception as e:
        logger.error(f"execute_sql failed: {e}")
        raise
