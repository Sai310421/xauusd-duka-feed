import json,lzma,tempfile,unittest
from pathlib import Path
from raw90_repair import REC,build_day,load_calendar,sha,run

RAW=lzma.compress(REC.pack(100,3300120,3300000,1.0,2.0)+REC.pack(200,3300120,3300000,1.0,2.0))

class RepairTests(unittest.TestCase):
    def test_partial_hour_failure_does_not_publish_day(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);legacy=root/'2026-09-01.csv';legacy.write_text('partial'*200)
            def fetch(url):
                if url.endswith('01h_ticks.bi5'):raise OSError('network')
                return RAW
            r=build_day(root,'2026-09-01',[0,1],retries=1,fetcher=fetch)
            self.assertEqual(r['status'],'INCOMPLETE');self.assertFalse((root/'verified_csv'/'2026-09-01.csv').exists())
            calls=[]
            def repair(url):calls.append(url);return RAW
            r=build_day(root,'2026-09-01',[0,1],retries=1,fetcher=repair)
            self.assertEqual(r['ticks'],4);self.assertEqual(len(calls),1);self.assertTrue(calls[0].endswith('01h_ticks.bi5'))
            self.assertEqual(build_day(root,'2026-09-01',[0,1],audit_only=True)['status'],'RAW_HOURS_COMPLETE')
            self.assertEqual(legacy.read_text(),'partial'*200)
    def test_tamper_and_truncation_block(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);r=build_day(root,'2026-09-01',[0],retries=1,fetcher=lambda _:RAW);self.assertEqual(r['ticks'],2)
            (root/'hourly/2026-09-01/00.bi5').write_bytes(b'bad')
            self.assertEqual(build_day(root,'2026-09-01',[0],audit_only=True)['status'],'INCOMPLETE')
            self.assertFalse((root/'verified_csv/2026-09-01.csv').exists());self.assertTrue(list((root/'quarantine').glob('*.csv')))
            self.assertEqual(build_day(root,'2026-09-02',[0],retries=1,fetcher=lambda _:lzma.compress(b'partial'))['status'],'INCOMPLETE')
    def test_calendar_pin_and_contiguous_days(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'calendar.json';raw=json.dumps({'symbol':'XAUUSD','source_reference':'fixture ONLY','days':{'2026-09-01':[0],'2026-09-03':[0]}}).encode();p.write_bytes(raw)
            with self.assertRaisesRegex(ValueError,'digest_mismatch'):load_calendar(p,'wrong',min_days=1)
            with self.assertRaisesRegex(ValueError,'coverage_incomplete'):load_calendar(p,sha(raw),min_days=1)
    def test_candidate_cannot_emit_certification_eligible_receipt(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            build_day(root,'2026-09-01',[0],fetcher=lambda _:RAW)
            c={'symbol':'XAUUSD','source_reference':'fixture ONLY','status':'RETRIEVAL_CANDIDATE_NOT_CERTIFIED','days':{'2026-09-01':[0]}}
            r=run(root,c,'fixture-pin',workers=1,audit_only=True)
            self.assertEqual(r['status'],'CANDIDATE_ACQUIRED_NOT_CERTIFIED')
    def test_scheduled_closed_day_requires_no_network(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(build_day(tmp,'2026-09-01',[],fetcher=lambda _:self.fail('unexpected request'))['status'],'SCHEDULED_CLOSED')

if __name__=='__main__':unittest.main()
