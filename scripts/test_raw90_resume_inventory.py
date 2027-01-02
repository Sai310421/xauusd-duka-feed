import json,lzma,tempfile,unittest,zipfile
from pathlib import Path
from unittest.mock import patch
from raw90_repair import REC,sha,source_hour_url
from raw90_resume_inventory import inventory
class ResumeTest(unittest.TestCase):
    def test_pin_restore_and_conflict(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);cal=root/"raw90_candidate_0.json";cal.write_text(json.dumps({"days":{"2026-08-21":[1,2]}}))
            raw=lzma.compress(REC.pack(100,3300120,3300000,1.0,2.0))
            v={"url":source_hour_url("2026-08-21",1),"sha256":sha(raw),"ticks":1}
            r={"calendar_sha256":sha(cal.read_bytes()),"days":{"2026-08-21":{"verified_hours":{"1":v},"errors":{"2":"open_hour_unavailable:2026-08-21:2:HTTPError"}}}}
            p=root/"0.zip"
            with zipfile.ZipFile(p,"w") as z:
                z.writestr("raw90_hour_receipt.json",json.dumps(r));z.writestr("hourly/2026-08-21/01.bi5",raw);z.writestr("hourly/2026-08-21/01.json",json.dumps(v))
            with patch("raw90_resume_inventory.PINS",[sha(p.read_bytes())]):
                x=inventory(root,root,root/"restore")
                self.assertEqual((len(x["verified"]),len(x["missing"])),(1,1));self.assertEqual(x["verified_ticks"],1)
                inventory(root,root,root/"restore")
                (root/"restore/hourly/2026-08-21/01.bi5").write_bytes(b"corrupt")
                with self.assertRaisesRegex(ValueError,"existing_raw_conflict"):inventory(root,root,root/"restore")
            with patch("raw90_resume_inventory.PINS",["bad"]):
                with self.assertRaisesRegex(ValueError,"prior_archive_pin_mismatch"):inventory(root,root)
if __name__=="__main__":unittest.main()
