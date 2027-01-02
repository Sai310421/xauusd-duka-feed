import unittest
from raw90_candidate_next import select
class NextBatchTest(unittest.TestCase):
    def test_never_repeat_verified_or_attempted_and_bound_one_per_day(self):
        row=lambda d,h:{"day":d,"hour":h}
        a,b,c,d,e=[row("2026-08-21",1),row("2026-08-21",2),row("2026-08-24",1),row("2026-08-24",2),row("2026-09-07",1)]
        r={"certified":False,"status":"CANDIDATE_ONLY_NOT_MARKET_CALENDAR_CERTIFIED",
           "verified_hours":1,"missing_hours":4,"expected_candidate_hours":5,"missing":[b,c,d,e]}
        result=select(r,[a],[c])
        self.assertEqual([(x["day"],x["hour"]) for x in result],[(b["day"],b["hour"]),(d["day"],d["hour"])])
        with self.assertRaisesRegex(ValueError,"partition_mismatch"):select(r,[b],[c])
        with self.assertRaisesRegex(ValueError,"bounded_candidate_required"):select(r,[a],[c],13)
if __name__=="__main__":unittest.main()
