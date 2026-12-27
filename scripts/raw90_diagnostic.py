"""Bounded diagnosis for previously missing source hours. Never certify."""
import datetime as dt,json,lzma,socket,time,urllib.error,urllib.request
from pathlib import Path
from raw90_repair import HOST,atomic,decode,sha
ROOT=Path("diagnostic")
def classify(exc):
    if isinstance(exc,urllib.error.HTTPError):
        return {"kind":"HTTPError","status":exc.code,"reason":str(exc.reason)[:200],"retry_after":exc.headers.get("Retry-After") if exc.headers else None}
    if isinstance(exc,urllib.error.URLError):
        return {"kind":"URLError","reason_type":type(exc.reason).__name__,"reason":str(exc.reason)[:200]}
    return {"kind":type(exc).__name__,"reason":str(exc)[:200]}
def run(targets,root,opener=urllib.request.urlopen,pause=time.sleep,*,timeout=25,max_consecutive_failures=None):
    root=Path(root);results=[];stop=None;consecutive=0
    for t in targets:
        if stop:break
        d=dt.date.fromisoformat(t["day"]);h=t["hour"];url=f"{HOST}/XAUUSD/{d.year}/{d.month-1:02d}/{d.day:02d}/{h:02d}h_ticks.bi5"
        row={**t,"url":url};start=time.monotonic()
        try:
            req=urllib.request.Request(url,headers={"User-Agent":"quantis-raw90-diagnostic/1"})
            with opener(req,timeout=timeout) as response:
                row["http_status"]=response.status
                raw=response.read()
            n=sum(1 for _ in decode(raw))
            p=root/"hourly"/t["day"]/f"{h:02d}.bi5"
            receipt={"url":url,"sha256":sha(raw),"ticks":n}
            atomic(p,raw);atomic(p.with_suffix(".json"),json.dumps(receipt,sort_keys=True).encode())
            row.update(status="RECOVERED",**receipt)
        except (OSError,ValueError,lzma.LZMAError) as exc:
            error=classify(exc);row.update(status="FAILED",error=error)
            # Respect access denial/rate limit; don't use proxy/identity changes.
            if error.get("status") in (401,403,429) or error.get("retry_after"):
                stop="SOURCE_BACKOFF_OR_ACCESS_DENIED"
        consecutive=0 if row["status"]=="RECOVERED" else consecutive+1
        if not stop and max_consecutive_failures is not None and consecutive>=max_consecutive_failures:stop="CONSECUTIVE_FAILURE_LIMIT"
        row["elapsed_seconds"]=round(time.monotonic()-start,3)
        results.append(row)
        print("DIAGNOSTIC_HEARTBEAT "+json.dumps(row,sort_keys=True),flush=True)
        atomic(root/"diagnostic.json",json.dumps({"scope":"DIAGNOSTIC_ONLY","targets":len(targets),"attempted":len(results),"stop":stop,"results":results},indent=2).encode())
        if not stop:pause(2)
    return results,stop
if __name__=="__main__":
    targets=json.loads(Path("calendars/raw90_diagnostic_targets.json").read_text())
    if not 1<=len(targets)<=12:raise ValueError("bounded_probe_required")
    run(targets,ROOT)
