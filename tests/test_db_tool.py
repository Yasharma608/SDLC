import pytest
from unittest.mock import MagicMock, patch


# ---------------------------------------------------------------------------
# get_schema_info
# ---------------------------------------------------------------------------

def test_get_schema_info_returns_tables():
    mock_inspector = MagicMock()
    mock_inspector.get_table_names.return_value = ["users", "orders"]
    mock_inspector.get_columns.side_effect = lambda table: [
        {"name": "id", "type": "INTEGER"},
        {"name": "name", "type": "VARCHAR"},
    ]

    with patch("src.tools.db_tool._engine") as mock_engine, \
         patch("src.tools.db_tool.inspect", return_value=mock_inspector):
        from src.tools.db_tool import get_schema_info
        result = get_schema_info()

    assert "users" in result
    assert "orders" in result
    assert result["users"][0]["name"] == "id"


def test_get_schema_info_no_db_url():
    with patch("src.tools.db_tool._engine", side_effect=ValueError("DB_URL is not configured in settings.")):
        from src.tools.db_tool import get_schema_info
        with pytest.raises(ValueError, match="DB_URL"):
            get_schema_info()


# ---------------------------------------------------------------------------
# run_migration
# ---------------------------------------------------------------------------

def test_run_migration_calls_alembic(tmp_path):
    (tmp_path / "alembic.ini").write_text("[alembic]\n")

    mock_gen = MagicMock()
    mock_gen.returncode = 0
    mock_gen.stdout = "Generated"
    mock_gen.stderr = ""

    mock_upgrade = MagicMock()
    mock_upgrade.returncode = 0
    mock_upgrade.stdout = "Upgraded"
    mock_upgrade.stderr = ""

    with patch("src.tools.db_tool.settings") as mock_settings, \
         patch("src.tools.db_tool.subprocess.run", side_effect=[mock_gen, mock_upgrade]) as mock_run:
        mock_settings.git_repo_path = str(tmp_path)
        from src.tools.db_tool import run_migration
        result = run_migration("add users table")

    assert mock_run.call_count == 2
    assert result["description"] == "add users table"
    assert result["generate_output"] == "Generated"
    assert result["upgrade_output"] == "Upgraded"


def test_run_migration_no_alembic_ini(tmp_path):
    with patch("src.tools.db_tool.settings") as mock_settings:
        mock_settings.git_repo_path = str(tmp_path)
        from src.tools.db_tool import run_migration
        with pytest.raises(FileNotFoundError, match="alembic.ini"):
            run_migration("some migration")


# ---------------------------------------------------------------------------
# execute_sql
# ---------------------------------------------------------------------------

def test_execute_sql_select():
    mock_row = MagicMock()
    mock_row._mapping = {"id": 1, "name": "Alice"}

    mock_result = MagicMock()
    mock_result.__iter__ = MagicMock(return_value=iter([mock_row]))

    mock_conn = MagicMock()
    mock_conn.__enter__ = MagicMock(return_value=mock_conn)
    mock_conn.__exit__ = MagicMock(return_value=False)
    mock_conn.execute.return_value = mock_result

    mock_engine = MagicMock()
    mock_engine.connect.return_value = mock_conn

    with patch("src.tools.db_tool._engine", return_value=mock_engine), \
         patch("src.tools.db_tool.text", side_effect=lambda s: s):
        from src.tools.db_tool import execute_sql
        result = execute_sql("SELECT * FROM users")

    assert result["rows"] == [{"id": 1, "name": "Alice"}]
    assert result["count"] == 1


def test_execute_sql_insert():
    mock_result = MagicMock()
    mock_result.__iter__ = MagicMock(side_effect=TypeError("not iterable"))
    mock_result.rowcount = 3

    mock_conn = MagicMock()
    mock_conn.__enter__ = MagicMock(return_value=mock_conn)
    mock_conn.__exit__ = MagicMock(return_value=False)
    mock_conn.execute.return_value = mock_result

    mock_engine = MagicMock()
    mock_engine.connect.return_value = mock_conn

    # Simulate the inner try/except branch: iterating rows raises, so rowcount is used
    def fake_execute_sql(sql):
        engine = mock_engine
        with engine.connect() as conn:
            result = conn.execute(sql)
            conn.commit()
            try:
                rows = [dict(row._mapping) for row in result]
                return {"rows": rows, "count": len(rows)}
            except Exception:
                return {"rows": [], "count": result.rowcount}

    with patch("src.tools.db_tool._engine", return_value=mock_engine), \
         patch("src.tools.db_tool.text", side_effect=lambda s: s):
        from src.tools.db_tool import execute_sql
        # We patch the iteration to raise so the except branch fires
        mock_result._mapping = None
        # Make dict(row._mapping) fail by making __iter__ raise
        type(mock_result).__iter__ = lambda self: (_ for _ in ()).throw(Exception("no rows"))

        result = execute_sql("INSERT INTO users VALUES (1, 'Bob')")

    assert result["rows"] == []
    assert result["count"] == 3
