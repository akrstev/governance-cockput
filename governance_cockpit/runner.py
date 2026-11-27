"""Runs the Governance Checks in the background and reports progress to the app."""
from __future__ import annotations

import base64
import json
import os
import threading
import traceback
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone

from . import engine
from .collibra import CollibraReader
from .settings import Settings
from .summary import check_counts


def collibra_credentials(settings: Settings) -> tuple[str, str]:
    """COLLIBRA_USER/COLLIBRA_PASSWORD env vars (e.g. bound from secrets in app.yaml), else the secret scope."""
    user, password = os.environ.get("COLLIBRA_USER"), os.environ.get("COLLIBRA_PASSWORD")
    if user and password:
        return user, password
    from databricks.sdk import WorkspaceClient

    w = WorkspaceClient()

    def secret(key: str) -> str:
        value = w.secrets.get_secret(scope=settings.secret_scope, key=key).value or ""
        return base64.b64decode(value).decode("utf-8")

    return secret(settings.secret_user_key), secret(settings.secret_password_key)


@dataclass
class RunState:
    run_id: str = ""
    running: bool = False
    phase: str = ""
    fraction: float = 0.0
    error: str = ""
    started_at: datetime | None = None
    finished_at: datetime | None = None
    log: list[str] = field(default_factory=list)


class RunManager:
    """One background run at a time; the UI polls `state`."""

    def __init__(self, settings: Settings, store):
        self.settings = settings
        self.store = store
        self.state = RunState()
        self._lock = threading.Lock()

    def start(self, *, force_reaudit: bool = False) -> bool:
        with self._lock:
            if self.state.running:
                return False
            self.state = RunState(run_id=uuid.uuid4().hex, running=True, phase="Starting",
                                  started_at=datetime.now(timezone.utc))
        threading.Thread(target=self._run, args=(force_reaudit,), daemon=True).start()
        return True

    def _progress(self, phase: str, fraction: float) -> None:
        self.state.phase = phase
        self.state.fraction = max(0.0, min(1.0, fraction))
        if not self.state.log or self.state.log[-1] != phase:
            self.state.log.append(phase)

    def _run(self, force_reaudit: bool) -> None:
        s, run_id = self.settings, self.state.run_id
        try:
            self.store.ensure_schema()
            self.store.start_run(run_id, self.state.started_at, s.snapshot())
            reader = CollibraReader(s, *collibra_credentials(s))

            self._progress("Validating Collibra IDs", 0.02)
            problems = reader.validate_ids()
            if problems:
                raise RuntimeError("Configured Collibra IDs do not match Collibra:\n- " + "\n- ".join(problems))

            estate = reader.read_estate(lambda phase, f: self._progress(phase, 0.05 + 0.35 * f))

            from .ai import DatabricksAI

            result = engine.run_governance_checks(
                estate,
                ai=DatabricksAI(s),
                settings=s,
                verdicts=self.store.verdicts(),
                force_reaudit=force_reaudit,
                progress=lambda phase, f: self._progress(phase, 0.4 + 0.5 * f),
            )

            self._progress("Saving results", 0.92)
            self.store.save_verdicts(result.new_verdicts)
            products = [
                {"product_id": p.id, "name": p.name, "domain": p.domain, "status": p.status,
                 "owners": json.dumps(p.owners, ensure_ascii=False), "link": p.link}
                for p in estate.products
            ]
            self.store.complete_run(run_id, datetime.now(timezone.utc), result.findings, products,
                                    check_counts(result.findings, engine.ALL_CHECKS))
            self._progress("Done", 1.0)
        except Exception as e:  # noqa: BLE001 - every failure must be recorded on the run
            self.state.error = f"{type(e).__name__}: {e}"
            traceback.print_exc()
            try:
                self.store.fail_run(run_id, datetime.now(timezone.utc), self.state.error)
            except Exception:  # noqa: BLE001
                traceback.print_exc()
        finally:
            self.state.finished_at = datetime.now(timezone.utc)
            self.state.running = False
