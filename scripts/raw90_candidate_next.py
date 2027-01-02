"""One bounded candidate acquisition from the pinned consolidated checkpoint.

No existing source hour is downloaded again. Prior failed attempts are deferred
for separate incident review. Candidate schedule is not certified market hours.
"""
import json
from pathlib import Path
from raw90_repair import atomic
from raw90_resume_batch import pinned_zip,EXCEPTIONS,DIAG_PIN
from raw90_diagnostic import run

CONSOLIDATED_PIN="2f71d34392a11d2e0a8a5992a897e305ac5aa0f07cc3fb33426913295ece836f"
BATCH_PIN="05e4cc45f646a3c01eeba31444ce5c0214e0a8edb3769b013a2d0eb4b296ba8c"

def select(aggregate, receipts, attempted, limit=12):
    if not 1<=limit<=12 or aggregate.get("certified") is not False or aggregate.get("status")!="CANDIDATE_ONLY_NOT_MARKET_CALENDAR_CERTIFIED":
        raise ValueError("bounded_candidate_required")
    key=lambda x:(x["day"],x["hour"])
    verified={key(x) for x in receipts}
    missing={key(x) for x in aggregate["missing"]}
    if (len(verified)!=len(receipts) or len(missing)!=len(aggregate["missing"]) or verified&missing or
        len(verified)!=aggregate["verified_hours"] or len(missing)!=aggregate["missing_hours"] or
        len(verified|missing)!=aggregate["expected_candidate_hours"]):
        raise ValueError("consolidated_partition_mismatch")
    tried={key(x) for x in attempted}
    if not tried<=verified|missing:raise ValueError("prior_attempt_outside_inventory")
    # Spread the pilot across days rather than hammering one failing partition.
    chosen=[];days=set()
    for d,h in sorted(missing-tried):
        if d in EXCEPTIONS or d in days:continue
        chosen.append({"day":d,"hour":h,"previous_error":"UNATTEMPTED_IN_DIAGNOSTIC_BATCH"})
        days.add(d)
        if len(chosen)==limit:break
    return chosen

def main():
    with pinned_zip("consolidation.zip",CONSOLIDATED_PIN) as z:
        aggregate=json.loads(z.read("aggregate.json"))
        receipts=json.loads(z.read("verified_hour_receipts.json"))["verified"]
    attempted=[]
    for name,pin in (("diagnostic.zip",DIAG_PIN),("batch.zip",BATCH_PIN)):
        with pinned_zip(name,pin) as z:attempted+=json.loads(z.read("diagnostic.json"))["results"]
    targets=select(aggregate,receipts,attempted)
    root=Path("next_batch");root.mkdir()
    atomic(root/"selected.json",json.dumps({"scope":"CANDIDATE_ONLY","source_checkpoint":CONSOLIDATED_PIN,"targets":targets},indent=2).encode())
    if not targets:raise ValueError("no_new_candidate_hours")
    print("CANDIDATE_NEXT_BATCH_STARTED",len(targets),flush=True)
    results,stop=run(targets,root,timeout=45,max_consecutive_failures=3)
    print("CANDIDATE_NEXT_BATCH_RESULT",len(results),sum(x["status"]=="RECOVERED" for x in results),stop,flush=True)
    # A successful workflow is not a successful acquisition if source stopped.
    if stop:raise SystemExit(2)

if __name__=="__main__":main()
