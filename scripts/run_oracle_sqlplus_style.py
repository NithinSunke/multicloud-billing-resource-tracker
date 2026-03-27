#!/usr/bin/env python3
from __future__ import annotations

import argparse
import os
from pathlib import Path
import sys
from typing import Iterable, List

import oracledb


def load_env(env_path: Path) -> None:
    if not env_path.exists():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip())


def split_sqlplus_statements(path: Path) -> List[str]:
    statements: List[str] = []
    buffer: List[str] = []
    in_plsql_block = False
    continue_on_error = True
    lines = path.read_text(encoding="utf-8").splitlines()

    def flush_buffer() -> None:
        nonlocal buffer, in_plsql_block
        text = "\n".join(buffer).strip()
        if text:
            statements.append(text)
        buffer = []
        in_plsql_block = False

    for line in lines:
        stripped = line.strip()
        upper = stripped.upper()

        if not stripped:
            if buffer:
                buffer.append(line)
            continue

        if not buffer and (upper.startswith("PROMPT ") or upper.startswith("SET ")):
            continue

        if upper.startswith("WHENEVER SQLERROR CONTINUE"):
            statements.append("__MODE__:CONTINUE")
            continue

        if upper.startswith("WHENEVER SQLERROR EXIT"):
            statements.append("__MODE__:EXIT")
            continue

        if stripped.startswith("@@"):
            flush_buffer()
            include_path = (path.parent / stripped[2:].strip()).resolve()
            statements.extend(split_sqlplus_statements(include_path))
            continue

        if upper in {"DECLARE", "BEGIN"} or upper.startswith("CREATE OR REPLACE PACKAGE") or upper.startswith(
            "CREATE OR REPLACE PACKAGE BODY"
        ):
            in_plsql_block = True

        if stripped == "/":
            flush_buffer()
            continue

        buffer.append(line)

        if not in_plsql_block and stripped.endswith(";"):
            flush_buffer()

    flush_buffer()
    return statements


def run_statements(statements: Iterable[str], dsn: str, user: str, password: str) -> int:
    continue_on_error = True
    error_count = 0

    with oracledb.connect(user=user, password=password, dsn=dsn) as connection:
        with connection.cursor() as cursor:
            for idx, statement in enumerate(statements, start=1):
                if statement == "__MODE__:CONTINUE":
                    continue_on_error = True
                    print("MODE CONTINUE_ON_ERROR")
                    continue
                if statement == "__MODE__:EXIT":
                    continue_on_error = False
                    print("MODE EXIT_ON_ERROR")
                    continue

                preview = " ".join(statement.split())[:140]
                print(f"[{idx}] EXEC {preview}")
                try:
                    cursor.execute(statement)
                    connection.commit()
                except Exception as exc:  # noqa: BLE001
                    error_count += 1
                    print(f"[{idx}] ERROR {exc}", file=sys.stderr)
                    if not continue_on_error:
                        return error_count
    return error_count


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("sql_file", type=Path)
    parser.add_argument("--env-file", type=Path, default=Path("backend/.env"))
    args = parser.parse_args()

    load_env(args.env_file)
    user = os.environ["ORACLE_USER"]
    password = os.environ["ORACLE_PASSWORD"]
    dsn = os.environ["ORACLE_DSN"]

    statements = split_sqlplus_statements(args.sql_file.resolve())
    return run_statements(statements, dsn=dsn, user=user, password=password)


if __name__ == "__main__":
    raise SystemExit(main())
