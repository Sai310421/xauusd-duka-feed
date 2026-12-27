import unittest
from raw90_resume_batch import select
class SelectTest(unittest.TestCase):
    def test_no_repeat_or_holiday(self):
        x=lambda d,h:{"day":d,"hour":h,"previous_error":"HTTPError"}
        inv={"scope":"CANDIDATE_ONLY","expected_hours":4,"verified":[x("2026-08-21",0)],"missing":[x("2026-08-21",1),x("2026-08-21",2),x("2026-09-07",1)]}
        self.assertEqual(select(inv,[x("2026-08-21",1)]),[x("2026-08-21",2)])
        with self.assertRaises(ValueError):select(inv,[x("2026-08-21",0)])
if __name__=="__main__":unittest.main()
