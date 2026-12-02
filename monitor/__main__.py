"""Manual monitoring CLI. Candidate sources are opt-in until validated."""
import argparse
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from .collector import Collector
from .store import Store

ROOT = Path(__file__).resolve().parents[1]

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("command", choices=["scan","report"])
    p.add_argument("--db", type=Path, default=ROOT/"private_data"/"radar.sqlite")
    p.add_argument("--registry", type=Path, default=ROOT/"site"/"vendors.json")
    p.add_argument("--company", action="append", help="Limit to named vendors")
    p.add_argument("--include-unvalidated", action="store_true", help="Explicitly test candidate URLs after reviewing access terms")
    p.add_argument("--days", type=int, default=7)
    p.add_argument("--output", type=Path, help="Private JSON report output; never under site/")
    args = p.parse_args()
    if args.days < 1:
        p.error("--days must be positive")
    for path in (args.db,args.output):
        if path and (ROOT/"site").resolve() in (path.resolve(), *path.resolve().parents):
            p.error("Monitoring data must not be stored in public site/")
    args.db.parent.mkdir(parents=True, exist_ok=True)
    vendors = json.loads(args.registry.read_text())
    selected = [v for v in vendors if not args.company or v["name"] in args.company]
    if args.company and set(args.company) != {v["name"] for v in selected}:
        p.error("Unknown company name")
    sources = {}
    for v in selected:
        for s in v["sources"]:
            row = sources.setdefault(s["url"], {"companies":set(),"segments":set(),"eligible":False})
            row["companies"].add(v["name"])
            row["segments"].add(s["segment"])
            row["eligible"] |= s.get("status") == "validated" or args.include_unvalidated
    store = Store(args.db)
    try:
        if args.command == "scan":
            collector = Collector()
            for url, info in sources.items():
                if not info["eligible"]:
                    print("SKIPPED (unvalidated)",url)
                    continue
                try:
                    print(store.observe(url,collector.fetch(url,store.previous(url))),url)
                except Exception as exc:
                    store.record_error(url,exc)
                    print("ERROR",url,str(exc)[:200])
        since = (datetime.now(timezone.utc)-timedelta(days=args.days)).isoformat()
        health = {x["url"]:x for x in store.health()}
        coverage = []
        for url, info in sources.items():
            coverage.append({"url":url,"companies":sorted(info["companies"]),"segments":sorted(info["segments"]),
                             "eligible_for_scan":info["eligible"],"health":health.get(url,{"status":"not_checked"})})
        changes = []
        for c in store.candidates(since):
            if c["url"] in sources:
                c["companies"] = sorted(sources[c["url"]]["companies"])
                changes.append(c)
        report = {"since":since,"generated_at":datetime.now(timezone.utc).isoformat(),
                  "notice":"Private change candidates, not verified product announcements. Dates are detection dates.",
                  "coverage":coverage,"candidates":changes}
        if args.output:
            args.output.parent.mkdir(parents=True,exist_ok=True)
            args.output.write_text(json.dumps(report,indent=2))
        print(f"{len(coverage)} sources; {len(changes)} change candidates in window")
        if args.command == "scan" and any(info["eligible"] and health.get(url,{}).get("status")=="error" for url,info in sources.items()):
            return 1
        return 0
    finally:
        store.close()

if __name__ == "__main__":
    raise SystemExit(main())
