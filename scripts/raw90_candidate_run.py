"""Acquire an unapproved candidate range; never issue a certified receipt."""
import argparse,json
from pathlib import Path
from raw90_repair import load_calendar,run,sha,atomic
def main():
    p=argparse.ArgumentParser();p.add_argument("--root",required=True);p.add_argument("--calendar",required=True);a=p.parse_args()
    pin=sha(Path(a.calendar).read_bytes())
    cal=load_calendar(a.calendar,pin,min_days=1)
    if cal["status"]!="RETRIEVAL_CANDIDATE_NOT_CERTIFIED":raise ValueError("candidate_calendar_required")
    r=run(a.root,cal,pin,workers=4,retries=2)
    r["status"]="CANDIDATE_INCOMPLETE" if r["incomplete_days"] else "CANDIDATE_ACQUIRED_NOT_CERTIFIED"
    r["calendar_status"]=cal["status"]
    atomic(Path(a.root)/"raw90_hour_receipt.json",json.dumps(r,indent=2,sort_keys=True).encode())
    print("CANDIDATE_RESULT",r["status"],"ticks",r["total_ticks"],"incomplete_days",len(r["incomplete_days"]),flush=True)
    # Any unverified open hour fails the candidate acquisition job.
    return 2 if r["incomplete_days"] else 0
if __name__=="__main__":raise SystemExit(main())
