#!/usr/bin/env python3
"""Build closed UTC M1 bid bars from ordered raw CSV partitions."""
import argparse
import csv
import datetime as dt
import hashlib
import json
import math
from pathlib import Path

def build(paths, output):
    output=Path(output)
    if any(Path(p).resolve()==output.resolve() for p in paths):
        raise ValueError("output must not overwrite raw input")
    output.parent.mkdir(parents=True,exist_ok=True)
    tmp=output.with_suffix(output.suffix+".tmp")
    last=None; minute=None; bar=None; ticks=0; bars=0; sources=[]
    try:
        with tmp.open("w",newline="",encoding="utf-8") as out:
            w=csv.writer(out);w.writerow(["time","open","high","low","close","tick_count"])
            for p in paths:
                p=Path(p); digest=hashlib.sha256()
                with p.open("rb") as raw:
                    for block in iter(lambda:raw.read(1024*1024),b""):digest.update(block)
                sources.append({"path":str(p),"sha256":digest.hexdigest()})
                with p.open(newline="",encoding="utf-8") as f:
                    for row in csv.DictReader(f):
                        t=dt.datetime.fromisoformat(row["time"].replace("Z","+00:00"))
                        if t.tzinfo is None:raise ValueError("timezone required")
                        t=t.astimezone(dt.timezone.utc)
                        bid=float(row["bid"]);ask=float(row["ask"])
                        if not math.isfinite(bid) or not math.isfinite(ask) or not 0<bid<=ask:raise ValueError("invalid quote")
                        if last is not None and t<last:raise ValueError("unordered ticks")
                        last=t;m=t.replace(second=0,microsecond=0)
                        if m!=minute:
                            if bar is not None:w.writerow([minute.isoformat(),*bar]);bars+=1
                            minute=m;bar=[bid,bid,bid,bid,1]
                        else:
                            bar[1]=max(bar[1],bid);bar[2]=min(bar[2],bid);bar[3]=bid;bar[4]+=1
                        ticks+=1
                print(json.dumps({"heartbeat":str(p),"ticks":ticks,"closed_bars":bars}),flush=True)
            # Last observed minute is not proven closed by a later quote.
        if not bars:raise ValueError("no closed bars")
        tmp.replace(output)
    finally:
        tmp.unlink(missing_ok=True)
    manifest={"kind":"OHLC","price_basis":"bid","timeframe":"M1","timezone":"UTC","ticks":ticks,"bars":bars,"last_minute_excluded":True,"sources":sources}
    output.with_suffix(output.suffix+".json").write_text(json.dumps(manifest,indent=2),encoding="utf-8")
    return manifest

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--input",nargs="+",required=True);p.add_argument("--output",required=True)
    a=p.parse_args();print(json.dumps(build(sorted(a.input),a.output)))
