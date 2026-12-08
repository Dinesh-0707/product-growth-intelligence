"""Load raw files into PostgreSQL and read dbt marts back."""
from __future__ import annotations

import io

import pandas as pd
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

from . import config


def engine() -> Engine:
    return create_engine(config.DATABASE_URL)


def copy_frame(eng: Engine, frame: pd.DataFrame, schema: str, table: str) -> None:
    """Replace `schema.table` with `frame`, using COPY for speed."""
    with eng.begin() as conn:
        conn.execute(text(f"create schema if not exists {schema}"))
        # CASCADE drops dependent dbt views; the following dbt run recreates them.
        conn.execute(text(f"drop table if exists {schema}.{table} cascade"))
        frame.head(0).to_sql(table, conn, schema=schema, index=False)
        buffer = io.StringIO()
        frame.to_csv(buffer, index=False, header=False)
        cursor = conn.connection.cursor()
        with cursor.copy(f"copy {schema}.{table} from stdin with (format csv)") as copy:
            copy.write(buffer.getvalue())


def load_raw() -> dict[str, int]:
    eng = engine()
    counts = {}
    for path in sorted((config.DATA_DIR / "raw").glob("*.parquet")):
        frame = pd.read_parquet(path)
        copy_frame(eng, frame, "raw", path.stem)
        counts[path.stem] = len(frame)
    if not counts:
        raise FileNotFoundError("No raw files. Run `python -m growth.simulate` first.")
    return counts


def read_table(name: str, schema: str = "analytics") -> pd.DataFrame:
    return pd.read_sql(f"select * from {schema}.{name}", engine())
