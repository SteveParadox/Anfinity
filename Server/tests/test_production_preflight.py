from sqlalchemy import Column, Integer, MetaData, Table, create_engine

from app.production_preflight import schema_gaps


def test_schema_gate_detects_missing_tables_and_columns_without_changing_database():
    engine = create_engine("sqlite://")
    actual = MetaData()
    Table("users", actual, Column("id", Integer, primary_key=True))
    actual.create_all(engine)
    expected = MetaData()
    Table("users", expected, Column("id", Integer), Column("session_version", Integer))
    Table("audit_log", expected, Column("id", Integer))
    with engine.connect() as connection:
        gaps = schema_gaps(connection, expected)
        assert "missing column: users.session_version" in gaps
        assert "missing table: audit_log" in gaps
        assert schema_gaps(connection, actual) == []
        assert schema_gaps(connection, expected) == gaps
    engine.dispose()
