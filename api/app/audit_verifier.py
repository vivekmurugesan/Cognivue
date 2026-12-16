"""Audit chain verifier: the ``audit`` container.

Connects as ``cognivue_auditor``, which can only execute the verification
functions. Every interval it recomputes every chain's hashes and exposes the
result as Prometheus metrics; a broken chain is logged at ERROR so alerting
picks it up.
"""

from __future__ import annotations

import logging
import time

from prometheus_client import Gauge, start_http_server
from sqlalchemy import create_engine, text

from app.config import get_settings
from app.observability import configure_logging

log = logging.getLogger("cognivue.audit")

CHAIN_VALID = Gauge("cognivue_audit_chain_valid", "1 if the audit chain verifies", ["chain"])
CHAIN_LENGTH = Gauge("cognivue_audit_chain_events", "Events verified in the chain", ["chain"])
LAST_RUN = Gauge("cognivue_audit_last_verification_timestamp", "Unix time of last verification")
ALL_VALID = Gauge("cognivue_audit_all_chains_valid", "1 if every audit chain verifies")


def verify_all(engine) -> bool:  # noqa: ANN001
    ok = True
    with engine.connect() as conn:
        chains = conn.execute(text("SELECT audit_chains()")).scalars().all()
        for chain in chains:
            row = conn.execute(text("SELECT * FROM audit_verify_chain(:c)"), {"c": chain}).one()
            CHAIN_VALID.labels(chain).set(1 if row.valid else 0)
            CHAIN_LENGTH.labels(chain).set(row.checked)
            if not row.valid:
                ok = False
                log.error(
                    "audit_chain_broken", extra={"chain": chain, "first_bad_seq": row.first_bad_seq}
                )
    ALL_VALID.set(1 if ok else 0)
    LAST_RUN.set(time.time())
    log.info("audit_verification_complete", extra={"chains": len(chains), "valid": ok})
    return ok


def main() -> None:
    configure_logging()
    settings = get_settings()
    settings.validate_for_environment()
    engine = create_engine(settings.database_url("auditor"), pool_pre_ping=True)
    start_http_server(settings.audit_metrics_port)
    while True:
        try:
            verify_all(engine)
        except Exception:  # noqa: BLE001 - keep running; surface via logs and metrics
            log.exception("audit_verification_failed")
            ALL_VALID.set(0)
        time.sleep(settings.audit_verify_interval_seconds)


if __name__ == "__main__":
    main()
