#!/usr/bin/env python3
"""Strict direct Dukascopy raw-hour repair path; never certify a partial day.

Use an independently verified calendar and SHA pin. This intentionally does not
reuse legacy daily CSVs as source evidence. No OHLC, interpolation or dedup.
"""
import argparse,csv,datetime as dt,hashlib,json,lzma,math,os,struct,time,urllib.request
from concurrent.futures import ThreadPoolExecutor,as_completed
from pathlib import Path

REC=struct.Struct('>3I2f')
HOST='https://datafeed.dukascopy.com/datafeed'
UTC=dt.timezone.utc


def sha(data):return hashlib.sha256(data).hexdigest()


def atomic(path,data):
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_suffix(path.suffix+'.tmp');tmp.write_bytes(data);os.replace(tmp,path)


def load_calendar(path,pin,min_days=90):
    raw=Path(path).read_bytes()
    if sha(raw)!=pin:raise ValueError('trusted_calendar_digest_mismatch')
    obj=json.loads(raw)
    if obj.get('symbol')!='XAUUSD' or not obj.get('source_reference'):raise ValueError('calendar_identity_missing')
    days=obj['days'];dates=sorted(dt.date.fromisoformat(k) for k in days)
    if not dates or len(dates)!=(dates[-1]-dates[0]).days+1:raise ValueError('calendar_day_coverage_incomplete')
    for day,hours in days.items():
        if not isinstance(hours,list) or len(hours)!=len(set(hours)) or any(type(h) is not int or not 0<=h<24 for h in hours):raise ValueError('invalid_open_hours:'+day)
    if sum(bool(h) for h in days.values())<min_days:raise ValueError('less_than_required_market_days')
    return obj


def decode(raw):
    plain=lzma.decompress(raw)
    if not plain or len(plain)%REC.size:raise ValueError('empty_or_truncated_bi5')
    previous=-1
    for ms,ask,bid,askv,bidv in REC.iter_unpack(plain):
        if not previous<=ms<3600000 or not 0<bid<=ask or not all(math.isfinite(x) and x>=0 for x in (askv,bidv)):
            raise ValueError('invalid_raw_quote')
        previous=ms
        yield ms,ask,bid,askv,bidv


def fetch(url):
    req=urllib.request.Request(url,headers={'User-Agent':'quantis-raw90-hour-repair/3'})
    with urllib.request.urlopen(req,timeout=20) as response:
        return response.read()


def source_hour_url(day,hour):
    date=dt.date.fromisoformat(day)
    if type(hour) is not int or not 0<=hour<24:raise ValueError("invalid_source_hour")
    return f'{HOST}/XAUUSD/{date.year}/{date.month-1:02d}/{date.day:02d}/{hour:02d}h_ticks.bi5'

def acquire_hour(root,day,hour,*,retries=3,fetcher=fetch,audit_only=False):
    path=Path(root)/'hourly'/day/f'{hour:02d}.bi5'
    receipt=path.with_suffix('.json')
    url=source_hour_url(day,hour)
    try:
        data=path.read_bytes();r=json.loads(receipt.read_text());n=sum(1 for _ in decode(data))
        if r=={'url':url,'sha256':sha(data),'ticks':n}:return r
    except (OSError,ValueError,lzma.LZMAError,TypeError):pass
    if audit_only:raise RuntimeError('unverified_hour_cache:'+day+':'+str(hour))
    last=None
    for attempt in range(retries):
        try:
            data=fetcher(url);n=sum(1 for _ in decode(data));r={'url':url,'sha256':sha(data),'ticks':n}
            atomic(path,data);atomic(receipt,json.dumps(r,sort_keys=True).encode());return r
        except (OSError,ValueError,lzma.LZMAError) as exc:
            last=exc
            if attempt+1<retries:time.sleep(min(2**attempt,4))
    raise RuntimeError(f'open_hour_unavailable:{day}:{hour}:{type(last).__name__}')


def build_day(root,day,hours,*,retries=3,fetcher=fetch,audit_only=False):
    root=Path(root);receipts={};errors={}
    out=root/'verified_csv'/f'{day}.csv'
    def quarantine():
        if out.exists():
            dst=root/'quarantine'/f'{day}-{sha(out.read_bytes())}.csv';dst.parent.mkdir(parents=True,exist_ok=True);os.replace(out,dst)
    for hour in sorted(hours):
        try:receipts[str(hour)]=acquire_hour(root,day,hour,retries=retries,fetcher=fetcher,audit_only=audit_only)
        except RuntimeError as exc:errors[str(hour)]=str(exc)
        print(f'RAW_HOUR_HEARTBEAT day={day} hour={hour:02d} status={"VERIFIED" if str(hour) in receipts else "FAILED"} verified_hours={len(receipts)}/{len(hours)} ticks={receipts.get(str(hour),{}).get("ticks",0)}',flush=True)
    if errors:
        quarantine()
        return {'day':day,'status':'INCOMPLETE','errors':errors,'verified_hours':receipts}
    if not hours:
        quarantine()
        return {'day':day,'status':'SCHEDULED_CLOSED','verified_hours':{}}
    # Only publish a derived CSV after all independently scheduled open hours have verified raw bytes.
    out.parent.mkdir(parents=True,exist_ok=True)
    temp=out.with_suffix('.tmp');count=0
    with temp.open('w',newline='',encoding='utf-8') as f:
        w=csv.writer(f);w.writerow(['time','bid','ask','bid_size','ask_size'])
        for hour in sorted(hours):
            data=(root/'hourly'/day/f'{hour:02d}.bi5').read_bytes()
            if sha(data)!=receipts[str(hour)]['sha256']:raise ValueError('hour_mutated_during_conversion')
            base=dt.datetime.combine(dt.date.fromisoformat(day),dt.time(hour),UTC)
            for ms,ask,bid,askv,bidv in decode(data):
                stamp=base+dt.timedelta(milliseconds=ms)
                w.writerow([stamp.isoformat(),f'{bid/1000:.3f}',f'{ask/1000:.3f}',repr(bidv),repr(askv)]);count+=1
    if count!=sum(x['ticks'] for x in receipts.values()):temp.unlink(missing_ok=True);raise ValueError('derived_tick_count_mismatch')
    os.replace(temp,out)
    return {'day':day,'status':'RAW_HOURS_COMPLETE','ticks':count,'csv_sha256':sha(out.read_bytes()),'verified_hours':receipts}


def run(root,calendar,pin,workers=4,retries=3,audit_only=False):
    if not 1<=workers<=8 or not 1<=retries<=5:raise ValueError('bounded_workers_or_retries_required')
    root=Path(root);root.mkdir(parents=True,exist_ok=True);result={};total=0
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures={pool.submit(build_day,root,d,h,retries=retries,audit_only=audit_only):d for d,h in calendar['days'].items()}
        for future in as_completed(futures):
            day=futures[future]
            try:r=future.result()
            except Exception as exc:r={'day':day,'status':'INCOMPLETE','error':str(exc)}
            result[day]=r;total+=r.get('ticks',0)
            print(f'RAW_REPAIR_HEARTBEAT days={len(result)}/{len(futures)} day={day} status={r["status"]} cumulative_ticks={total}',flush=True)
            atomic(root/'repair_progress.json',json.dumps({'calendar_sha256':pin,'days':result},indent=2).encode())
    incomplete=[d for d,r in result.items() if r['status']=='INCOMPLETE']
    candidate=calendar.get('status')=='RETRIEVAL_CANDIDATE_NOT_CERTIFIED'
    report={'schema':'duka-hour-repair/1','calendar_sha256':pin,'source_reference':calendar['source_reference'],'status':('CANDIDATE_INCOMPLETE' if incomplete else 'CANDIDATE_ACQUIRED_NOT_CERTIFIED') if candidate else ('BLOCKED' if incomplete else 'RAW_HOURS_COMPLETE_PENDING_INDEPENDENT_CERTIFICATION'),'observed_trading_days':sum(r['status']=='RAW_HOURS_COMPLETE' for r in result.values()),'total_ticks':total,'incomplete_days':sorted(incomplete),'days':result}
    atomic(root/'raw90_hour_receipt.json',json.dumps(report,indent=2,sort_keys=True).encode());return report


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--root',required=True);ap.add_argument('--calendar',required=True);ap.add_argument('--calendar-sha256',required=True);ap.add_argument('--workers',type=int,default=4);ap.add_argument('--retries',type=int,default=3);ap.add_argument('--audit-only',action='store_true');a=ap.parse_args()
    calendar=load_calendar(a.calendar,a.calendar_sha256);report=run(a.root,calendar,a.calendar_sha256,a.workers,a.retries,a.audit_only)
    raise SystemExit(2 if report['incomplete_days'] else 0)

if __name__=='__main__':main()
