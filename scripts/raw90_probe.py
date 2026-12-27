"""Bounded source connectivity test; never certifies market coverage."""
import json,sys
from pathlib import Path
from raw90_repair import acquire_hour
ROOT=Path("probe")
# Two ordinary weekdays, with one observed and one missing hour per day in the legacy dataset.
TARGETS=[("2026-08-24",19),("2026-08-24",12),("2026-11-12",0),("2026-11-12",12)]
def main():
    result=[]
    for day,hour in TARGETS:
        try:
            r=acquire_hour(ROOT,day,hour,retries=2)
            r.update(day=day,hour=hour,status="FETCHED")
        except RuntimeError as exc:
            r={"day":day,"hour":hour,"status":"FAILED","error":str(exc)}
        result.append(r)
        print("SOURCE_PROBE_HEARTBEAT "+json.dumps(r,sort_keys=True),flush=True)
    ROOT.mkdir(exist_ok=True)
    (ROOT/"probe.json").write_text(json.dumps({"scope":"CONNECTIVITY_ONLY","hours":result},indent=2))
    return int(any(r["status"]!="FETCHED" for r in result))
if __name__=="__main__":sys.exit(main())
