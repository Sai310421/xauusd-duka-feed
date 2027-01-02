"""Audit previous candidate ZIPs and write a deterministic missing-hour inventory."""
import argparse,json,zipfile
from pathlib import Path
from raw90_repair import sha,decode,atomic,source_hour_url
PINS=["a95a2a33c1038e5f39b12d4de4255a618906cdc699f124b85afa148cac71a2eb","cfad07c4cbe75b15033735c54d6c2e80b6f4136e2a1f507b983cbe076fa0db24","0a3bd708d43911c6c9282c600eaccb3a3d0b3f0be77799152188bb13d4ab1cc2","190a3cb3797422fdc8ad37246a9dd55c86a62df47d4477f7e5fb0a3059143ffa","cf8f90f8174b859e8c9d1121ef83dc67e19d76166ce8cc16898e04b0ec5f7dff"]
def inventory(zip_root,calendar_root,restore=None):
    seen=set();verified=[];missing=[];total=0
    for i,pin in enumerate(PINS):
        path=Path(zip_root)/f"{i}.zip"
        if sha(path.read_bytes())!=pin:raise ValueError("prior_archive_pin_mismatch")
        c=Path(calendar_root)/f"raw90_candidate_{i}.json"
        with zipfile.ZipFile(path) as z:
            r=json.loads(z.read("raw90_hour_receipt.json"));cal=json.loads(c.read_text())
            if r["calendar_sha256"]!=sha(c.read_bytes()):raise ValueError("prior_calendar_pin_mismatch")
            if set(r["days"])!=set(cal["days"]):raise ValueError("prior_day_inventory_mismatch")
            for day,hs in sorted(cal["days"].items()):
                receipts=r["days"][day].get("verified_hours",{})
                errors=r["days"][day].get("errors",{})
                if set(receipts)&set(errors) or set(receipts)|set(errors)!={str(h) for h in hs}:raise ValueError("prior_hour_inventory_mismatch")
                for h in hs:
                    key=(day,h)
                    if key in seen:raise ValueError("overlapping_shards")
                    seen.add(key)
                    if str(h) in receipts:
                        v=receipts[str(h)]
                        base=f"hourly/{day}/{h:02d}"
                        data=z.read(base+".bi5");record=json.loads(z.read(base+".json"))
                        if v.get("url")!=source_hour_url(day,h):raise ValueError("prior_raw_hour_url_mismatch")
                        if v!=record or v["sha256"]!=sha(data) or v["ticks"]!=sum(1 for _ in decode(data)):raise ValueError("prior_raw_hour_mismatch")
                        if restore is not None:
                            dst=Path(restore)/base
                            for target,content in ((dst.with_suffix(".bi5"),data),(dst.with_suffix(".json"),json.dumps(v,sort_keys=True).encode())):
                                if target.exists():
                                    if target.suffix==".bi5" and target.read_bytes()!=content:raise ValueError("existing_raw_conflict")
                                    if target.suffix==".json" and json.loads(target.read_text())!=v:raise ValueError("existing_receipt_conflict")
                                else:atomic(target,content)
                        verified.append({"day":day,"hour":h,"shard":i,**v});total+=v["ticks"]
                    else:missing.append({"day":day,"hour":h,"shard":i,"previous_error":errors[str(h)].rsplit(":",1)[1]})
            print(f"RESUME_INVENTORY_HEARTBEAT shard={i} verified={len(verified)} missing={len(missing)} ticks={total}",flush=True)
    return {"schema":"raw90-resume-inventory/1","scope":"CANDIDATE_ONLY","source_run":52071430854,"archive_pins":PINS,"expected_hours":len(seen),"verified_ticks":total,"verified":verified,"missing":missing}
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--zips",required=True);p.add_argument("--calendars",default="calendars");p.add_argument("--out",required=True);p.add_argument("--restore");a=p.parse_args()
    result=inventory(a.zips,a.calendars,a.restore);Path(a.out).write_text(json.dumps(result,sort_keys=True,indent=2)+"\n")
