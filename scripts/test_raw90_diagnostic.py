import io,lzma,tempfile,unittest,urllib.error
from email.message import Message
from pathlib import Path
from raw90_diagnostic import run
from raw90_repair import REC
class Response(io.BytesIO):
    status=200
class DiagnosticTest(unittest.TestCase):
    def test_access_stop_and_retry_after(self):
        calls=[]
        def fetch(req,**kw):
            calls.append(req.full_url);h=Message();h["Retry-After"]="120"
            raise urllib.error.HTTPError(req.full_url,429,"rate",h,None)
        with tempfile.TemporaryDirectory() as t:
            r,s=run([{"day":"2026-08-21","hour":1},{"day":"2026-08-21","hour":2}],t,fetch,lambda _:None)
            self.assertEqual(len(calls),1);self.assertEqual(r[0]["error"]["retry_after"],"120");self.assertEqual(s,"SOURCE_BACKOFF_OR_ACCESS_DENIED")
    def test_raw_receipt_saved(self):
        raw=lzma.compress(REC.pack(100,3300120,3300000,1.0,2.0))
        with tempfile.TemporaryDirectory() as t:
            r,s=run([{"day":"2026-08-21","hour":1}],t,lambda *a,**k:Response(raw),lambda _:None)
            self.assertEqual(r[0]["ticks"],1);self.assertEqual((Path(t)/"hourly/2026-08-21/01.bi5").read_bytes(),raw);self.assertIsNone(s)
if __name__=="__main__":unittest.main()
