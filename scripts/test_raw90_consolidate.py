import json,lzma,tempfile,unittest,zipfile
from pathlib import Path
from unittest.mock import patch
from raw90_repair import REC,sha,source_hour_url
from raw90_consolidate import consolidate

class ConsolidationTest(unittest.TestCase):
    def test_pin_url_and_exact_recovery(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            day="2026-08-21"; hour=1
            raw=lzma.compress(REC.pack(100,3300120,3300000,1.0,2.0))
            receipt={"url":source_hour_url(day,hour),"sha256":sha(raw),"ticks":1}
            def pack(url):
                p=root/"batch.zip"
                r={**receipt,"url":url}
                with zipfile.ZipFile(p,"w") as z:
                    z.writestr("diagnostic.json",json.dumps({"scope":"DIAGNOSTIC_ONLY","attempted":1,
                        "results":[{"day":day,"hour":hour,"status":"RECOVERED",**r}]}))
                    z.writestr(f"hourly/{day}/01.bi5",raw)
                    z.writestr(f"hourly/{day}/01.json",json.dumps(r))
                return p
            inv={"verified":[],"missing":[{"day":day,"hour":hour}],"expected_hours":1,"source_run":1}
            p=pack(receipt["url"])
            args=(root,root,[("batch",p)],root/"restored",root/"reports/aggregate.json")
            with patch("raw90_consolidate.inventory",return_value=inv) as inventory:
                with self.assertRaisesRegex(ValueError,"pin_inventory_required"):consolidate(*args)
                inventory.assert_not_called()
                with self.assertRaisesRegex(ValueError,"archive_sha256_mismatch"):
                    consolidate(*args,{"batch":"0"*64})
                inventory.assert_not_called()
                result=consolidate(*args,{"batch":sha(p.read_bytes())})
                self.assertEqual((result["verified_hours"],result["verified_ticks"],result["missing_hours"]),(1,1,0))
                self.assertFalse(result["certified"])
                p=pack(source_hour_url(day,2))
                with self.assertRaisesRegex(ValueError,"hour_receipt_mismatch:batch:url"):
                    consolidate(*args,{"batch":sha(p.read_bytes())})
if __name__=="__main__":unittest.main()
