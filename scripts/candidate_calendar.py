"""Candidate retrieval plan, NOT an independent trading calendar.

90 weekday session dates ending 2026-12-24, New York 18:00 -> 17:00
regular bullion hours. Dated exceptions must be independently resolved.
"""
import datetime as dt,json
from pathlib import Path
from zoneinfo import ZoneInfo
NY=ZoneInfo("America/New_York");UTC=dt.timezone.utc
SOURCE="https://www.dukascopy.com/swiss/english/forex/forex-trading-accounts/link/"
EXCEPTIONS=["2026-08-31","2026-09-07","2026-10-12","2026-11-11","2026-11-26","2026-11-27","2026-12-24"]
def make():
    end=dt.date(2026,12,24);sessions=[];d=end
    while len(sessions)<90:
        if d.weekday()<5:sessions.append(d)
        d-=dt.timedelta(days=1)
    days={}
    for s in sorted(sessions):
        t=dt.datetime.combine(s-dt.timedelta(days=1),dt.time(18),NY).astimezone(UTC)
        stop=dt.datetime.combine(s,dt.time(17),NY).astimezone(UTC)
        while t<stop:
            days.setdefault(t.date().isoformat(),[]).append(t.hour);t+=dt.timedelta(hours=1)
    start=dt.date.fromisoformat(min(days));end=dt.date.fromisoformat(max(days))
    while start<=end:
        days.setdefault(start.isoformat(),[]);start+=dt.timedelta(days=1)
    base={"symbol":"XAUUSD","status":"RETRIEVAL_CANDIDATE_NOT_CERTIFIED","source_reference":SOURCE,
          "unresolved_session_dates":EXCEPTIONS,"warning":"Regular-session hypothesis only. Missing hours on holidays remain unresolved; no closure is inferred from absent quotes."}
    return {**base,"candidate_session_dates":[s.isoformat() for s in sorted(sessions)],"days":dict(sorted(days.items()))}
if __name__=="__main__":
    c=make();root=Path("calendars");root.mkdir(exist_ok=True)
    (root/"raw90_candidate.json").write_text(json.dumps(c,indent=2,sort_keys=True)+"\n")
    keys=sorted(c["days"])
    # Five contiguous UTC slices; data is aggregated only after independent calendar review.
    for i in range(5):
        ks=keys[i*len(keys)//5:(i+1)*len(keys)//5]
        part={**c,"days":{k:c["days"][k] for k in ks},"shard":i}
        (root/f"raw90_candidate_{i}.json").write_text(json.dumps(part,indent=2,sort_keys=True)+"\n")
    print("candidate weekday sessions",len(c["candidate_session_dates"]),"hours",sum(map(len,c["days"].values())))
