"""Unity Catalog adapter: persists runs, Findings, per-run Data Product rows and the AI verdict cache."""
from __future__ import annotations

import json
from dataclasses import asdict, fields
from datetime import datetime
from typing import Any

from .model import Finding, Severity
from .settings import Settings

_FINDING_COLUMNS = [f.name for f in fields(Finding)]
_CHUNK = 500


def finding_to_record(run_id: str, f: Finding) -> dict[str, str]:
    record = asdict(f)
    record["severity"] = f.severity.value
    record["owners"] = json.dumps(f.owners, ensure_ascii=False)
    record["details"] = json.dumps(f.details, ensure_ascii=False, default=str)
    return {"run_id": run_id, **{k: str(v) for k, v in record.items()}}


def finding_from_record(r: dict[str, Any]) -> Finding:
    values: dict[str, Any] = {k: r.get(k) or "" for k in _FINDING_COLUMNS}
    values["severity"] = Severity(r["severity"])
    values["owners"] = json.loads(r.get("owners") or "[]")
    values["details"] = json.loads(r.get("details") or "{}")
    return Finding(**values)


class UnityCatalogStore:
    def __init__(self, settings: Settings):
        from databricks import sql
        from databricks.sdk.core import Config

        if not settings.warehouse_id:
            raise ValueError("DATABRICKS_WAREHOUSE_ID is not set")
        cfg = Config()
        self._connect = lambda: sql.connect(
            server_hostname=cfg.host.replace("https://", ""),
            http_path=f"/sql/1.0/warehouses/{settings.warehouse_id}",
            credentials_provider=lambda: cfg.authenticate,
        )
        self.prefix = f"`{settings.catalog}`.`{settings.schema}`"

    # ------------------------------------------------------------- plumbing
    def _execute(self, statement: str, params: dict | None = None) -> list[dict]:
        with self._connect() as conn, conn.cursor() as cur:
            cur.execute(statement, params or {})
            if cur.description is None:
                return []
            columns = [c[0] for c in cur.description]
            return [dict(zip(columns, row)) for row in cur.fetchall()]

    def _insert_json(self, table: str, columns: list[str], rows: list[dict[str, str]]) -> None:
        """Insert many string rows in a few statements by shipping them as one JSON parameter."""
        struct = ", ".join(f"`{c}`: STRING" for c in columns)
        column_list = ", ".join(f"`{c}`" for c in columns)
        for i in range(0, len(rows), _CHUNK):
            payload = json.dumps(rows[i:i + _CHUNK], ensure_ascii=False)
            self._execute(
                f"INSERT INTO {self.prefix}.{table} ({column_list}) "
                f"SELECT {column_list} FROM (SELECT inline(from_json(:payload, 'ARRAY<STRUCT<{struct}>>')))",
                {"payload": payload},
            )

    def ensure_schema(self) -> None:
        self._execute(f"CREATE SCHEMA IF NOT EXISTS {self.prefix}")
        self._execute(
            f"CREATE TABLE IF NOT EXISTS {self.prefix}.runs (run_id STRING, started_at TIMESTAMP, "
            "finished_at TIMESTAMP, status STRING, failure_reason STRING, settings_json STRING, counts_json STRING)"
        )
        finding_columns = ", ".join(f"`{c}` STRING" for c in ["run_id", *_FINDING_COLUMNS])
        self._execute(f"CREATE TABLE IF NOT EXISTS {self.prefix}.findings ({finding_columns})")
        self._execute(
            f"CREATE TABLE IF NOT EXISTS {self.prefix}.run_products (run_id STRING, product_id STRING, "
            "name STRING, domain STRING, status STRING, owners STRING, link STRING)"
        )
        self._execute(
            f"CREATE TABLE IF NOT EXISTS {self.prefix}.verdicts (cache_key STRING, verdict_json STRING, "
            "created_at TIMESTAMP)"
        )

    # ----------------------------------------------------------------- runs
    def start_run(self, run_id: str, started_at: datetime, settings_snapshot: dict) -> None:
        self._execute(
            f"INSERT INTO {self.prefix}.runs VALUES (:run_id, :started_at, NULL, 'running', NULL, :settings, NULL)",
            {"run_id": run_id, "started_at": started_at, "settings": json.dumps(settings_snapshot, default=str)},
        )

    def fail_run(self, run_id: str, finished_at: datetime, reason: str) -> None:
        self._execute(
            f"UPDATE {self.prefix}.runs SET status = 'failed', finished_at = :finished_at, "
            "failure_reason = :reason WHERE run_id = :run_id",
            {"run_id": run_id, "finished_at": finished_at, "reason": reason[:4000]},
        )

    def complete_run(self, run_id: str, finished_at: datetime, findings: list[Finding],
                     products: list[dict[str, str]], counts: dict) -> None:
        """Write Findings and product rows first, so a run only reads as succeeded once complete."""
        self._insert_json("findings", ["run_id", *_FINDING_COLUMNS],
                          [finding_to_record(run_id, f) for f in findings])
        self._insert_json("run_products", ["run_id", "product_id", "name", "domain", "status", "owners", "link"],
                          [{"run_id": run_id, **p} for p in products])
        self._execute(
            f"UPDATE {self.prefix}.runs SET status = 'succeeded', finished_at = :finished_at, "
            "counts_json = :counts WHERE run_id = :run_id",
            {"run_id": run_id, "finished_at": finished_at, "counts": json.dumps(counts)},
        )

    def runs(self, limit: int = 100) -> list[dict]:
        rows = self._execute(f"SELECT * FROM {self.prefix}.runs ORDER BY started_at DESC LIMIT {int(limit)}")
        for r in rows:
            r["counts"] = json.loads(r.pop("counts_json") or "{}")
            r["settings"] = json.loads(r.pop("settings_json") or "{}")
        return rows

    def findings(self, run_id: str) -> list[Finding]:
        rows = self._execute(f"SELECT * FROM {self.prefix}.findings WHERE run_id = :run_id", {"run_id": run_id})
        return [finding_from_record(r) for r in rows]

    def products(self, run_id: str) -> list[dict]:
        rows = self._execute(
            f"SELECT product_id, name, domain, status, owners, link FROM {self.prefix}.run_products "
            "WHERE run_id = :run_id ORDER BY name", {"run_id": run_id})
        for r in rows:
            r["owners"] = json.loads(r["owners"] or "[]")
        return rows

    # ------------------------------------------------------------- verdicts
    def verdicts(self) -> dict[str, dict]:
        rows = self._execute(f"SELECT cache_key, verdict_json FROM {self.prefix}.verdicts")
        return {r["cache_key"]: json.loads(r["verdict_json"]) for r in rows}

    def save_verdicts(self, verdicts: dict[str, dict]) -> None:
        if not verdicts:
            return
        rows = [{"cache_key": k, "verdict_json": json.dumps(v, ensure_ascii=False)} for k, v in verdicts.items()]
        for i in range(0, len(rows), _CHUNK):
            self._execute(
                f"MERGE INTO {self.prefix}.verdicts t USING (SELECT inline(from_json(:payload, "
                "'ARRAY<STRUCT<cache_key: STRING, verdict_json: STRING>>'))) s ON t.cache_key = s.cache_key "
                "WHEN MATCHED THEN UPDATE SET verdict_json = s.verdict_json, created_at = current_timestamp() "
                "WHEN NOT MATCHED THEN INSERT (cache_key, verdict_json, created_at) "
                "VALUES (s.cache_key, s.verdict_json, current_timestamp())",
                {"payload": json.dumps(rows[i:i + _CHUNK], ensure_ascii=False)},
            )
