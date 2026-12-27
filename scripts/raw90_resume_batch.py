"""One sequential bounded batch from independently restored missing inventory."""
import json,zipfile
from pathlib import Path
from raw90_repair import sha,decode
from raw90_diagnostic import run
INVENTORY_PIN="b5751c62601c256ff2135ba5c4f86996a7080bd478a8ce0c490afce357a683da"
DIAG_PIN="4a5afdc200be45aa43dcc8b1e5394476e286a8562e9e67727d7677e1073c6d0c"
EXCEPTIONS={"2026-08-31","2026-09-07","2026-10-12","2026-11-11","2026-11-26","2026-11-27","2026-12-24"}
def pinned_zip(path,pin):
    if sha(Path(path).read_bytes())!=pin:raise ValueError("checkpoint_archive_pin_mismatch")
    return zipfile.ZipFile(path)
def select(inv,diagnostic,limit=60):
    if not 1<=limit<=60 or inv["scope"]!="CANDIDATE_ONLY":raise ValueError("bounded_candidate_required")
    key=lambda x:(x["day"],x["hour"])
    verified={key(x) for x in inv["verified"]}
    missing={key(x) for x in inv["missing"]}
    if verified&missing or len(verified|missing)!=inv["expected_hours"]:raise ValueError("inventory_partition_mismatch")
    seen={key(x) for x in diagnostic}
    if not seen<=missing:raise ValueError("diagnostic_outside_missing_inventory")
    # Skip all previously diagnosed targets for this batch, even failures.
    # Candidate hours on unresolved holiday dates are deferred.
    candidates=[x for x in inv["missing"] if key(x) not in seen and x["day"] not in EXCEPTIONS and x["previous_error"]=="HTTPError"]
    return sorted(candidates,key=lambda x:(x["day"],x["hour"]))[:limit]
def main():
    with pinned_zip("inventory.zip",INVENTORY_PIN) as z:inv=json.loads(z.read("resume_inventory.json"))
    with pinned_zip("diagnostic.zip",DIAG_PIN) as z:
        d=json.loads(z.read("diagnostic.json"))
        for x in d["results"]:
            if x["status"]=="RECOVERED":
                base=f"hourly/{x['day']}/{x['hour']:02d}"
                raw=z.read(base+".bi5")
                if sha(raw)!=x["sha256"] or sum(1 for _ in decode(raw))!=x["ticks"]:raise ValueError("diagnostic_raw_mismatch")
    if d.get("stop"):raise ValueError("diagnostic_source_stop_requires_review")
    selected=select(inv,d["results"])
    print("MISSING_BATCH_STARTED",len(selected),flush=True)
    root=Path("batch");root.mkdir(exist_ok=True);(root/"selected.json").write_text(json.dumps(selected,indent=2))
    r,s=run(selected,root,timeout=45,max_consecutive_failures=3)
    print("MISSING_BATCH_RESULT",len(r),sum(x["status"]=="RECOVERED" for x in r),s,flush=True)
if __name__=="__main__":main()
