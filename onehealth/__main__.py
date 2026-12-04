"""Command line entry point.

    python -m onehealth build   # generate synthetic export, run pipeline, simulate reviews
    python -m onehealth eval    # extraction accuracy + privacy leak scan
    python -m onehealth serve   # web demo at http://127.0.0.1:8000
    python -m onehealth export-static site/app   # static demo for GitHub Pages
"""

from __future__ import annotations

import argparse
import json
import sys

from . import config, evaluate, pipeline, store, synth
from .review import simulate_reviews
from .vault import Vault

DEMO_CLINIC = "C1"  # left unreviewed so a presenter can review cases live


def build(seed: int, patients: int) -> dict:
    export_dir = config.DATA_DIR / "export"
    ds = synth.generate(seed=seed, n_patients=patients)
    synth.write(ds, export_dir)
    stats = pipeline.run(ds, config.DATA_DIR)
    db = store.connect(config.DATA_DIR / "analytics.db")
    vault = Vault(config.DATA_DIR / "vault.db")
    from .linked import seed_reports
    stats["owner_app"] = seed_reports(vault, db, ds.linked_reports)
    stats["cases"] = db.execute("SELECT COUNT(*) FROM cases").fetchone()[0]
    stats["simulated_reviews"] = simulate_reviews(db, vault, ds.truth, {DEMO_CLINIC})
    return stats


def run_eval() -> dict:
    ds = synth.load(config.DATA_DIR / "export")
    db = store.connect(config.DATA_DIR / "analytics.db")
    vault = Vault(config.DATA_DIR / "vault.db")
    return {"extraction": evaluate.extraction_metrics(db, vault, ds.truth),
            "privacy": evaluate.leak_scan(db, vault),
            "audit_chain_valid": vault.verify_audit_chain()}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="onehealth")
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    b.add_argument("--seed", type=int, default=7)
    b.add_argument("--patients", type=int, default=4000)
    sub.add_parser("eval")
    x = sub.add_parser("export-static")
    x.add_argument("out", nargs="?", default="site/app")
    a = sub.add_parser("agent", help="clinic-side agent: pull, process locally, send reports")
    a.add_argument("config")
    a.add_argument("--every", type=int, default=0, help="repeat every N minutes (0 = once)")
    d = sub.add_parser("demand", help="practices whose clients asked them to join")
    d.add_argument("--send", action="store_true", help="email practices that are due (run daily)")
    d.add_argument("--joined", metavar="KEY", help="mark a practice as joined and tell its clients")
    s = sub.add_parser("serve")
    s.add_argument("--host", default="127.0.0.1")
    s.add_argument("--port", type=int, default=8000)
    args = ap.parse_args(argv)

    if args.cmd == "build":
        print(json.dumps(build(args.seed, args.patients), indent=2))
    elif args.cmd == "eval":
        res = run_eval()
        print(json.dumps(res, indent=2))
        return 1 if res["privacy"]["leaks"] else 0
    elif args.cmd == "export-static":
        from pathlib import Path

        from .export_static import export
        print(json.dumps(export(Path(args.out)), indent=2))
    elif args.cmd == "demand":
        from . import demand, notify
        db = demand.connect()
        if args.joined:
            print(json.dumps({"owners_told": demand.mark_joined(db, args.joined, notify.from_env())}))
        if args.send:
            print(json.dumps({"emailed": demand.send_due(db, notify.from_env())}))
        print(json.dumps(demand.top(db), indent=2))
    elif args.cmd == "agent":
        import time
        from pathlib import Path

        from .agent import load_config, run_once
        cfg = load_config(Path(args.config))
        while True:
            print(json.dumps(run_once(cfg), default=str), flush=True)
            if not args.every:
                break
            time.sleep(args.every * 60)
    elif args.cmd == "serve":
        import uvicorn
        if not (config.DATA_DIR / "analytics.db").exists():
            build(7, 4000)
        uvicorn.run("onehealth.api:app", host=args.host, port=args.port)
    return 0


if __name__ == "__main__":
    sys.exit(main())
