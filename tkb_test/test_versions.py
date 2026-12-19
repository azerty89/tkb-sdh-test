from unittest import TestCase
from versions import decode,encode
from changes import identity,apply_history
from synthetic import schedule
from rules import STOP,WARN
import json


class Versions(TestCase):
    def setUp(self):
        self.rows=schedule()[0]
        a,b=self.rows[4:6]
        self.history=[(a,a._replace(lecturer=b.lecturer)),(b,b._replace(lecturer=a.lecturer))]
        self.config=dict(changes=self.history,batch_sizes={2:2},busy={(a.lecturer,a.session_date,"Cả ngày")},
                         locks={identity(b)},policy={"courses":{a.schedule_id:(STOP,WARN,a.session_date)},
                                                    "routes":{(a.room,b.room):(30,WARN)}})
        self.raw=encode(self.rows,*self.config.values())

    def test_roundtrip(self):
        saved=decode(self.raw.encode(),self.rows)
        self.assertEqual(saved,self.config)
        self.assertEqual(apply_history(self.rows,saved["changes"]),apply_history(self.rows,self.history))

    def test_invalid(self):
        for slot,value in [(1,"changed"),(3,[]),(3,[[1,-1]]),(4,[["GV 00","2027-03-09","Sáng"]]),
                           (5,[["TEST-99",1,"1"]]),(7,[["P01","P02",-1,WARN]])]:
            obj=json.loads(self.raw)
            obj[slot]=value
            with self.assertRaises(ValueError):
                decode(json.dumps(obj),self.rows)

    def test_no_foreign_data(self):
        obj=json.loads(self.raw)
        obj[2][0][-1]="someone@example.invalid"
        with self.assertRaises(ValueError):
            decode(json.dumps(obj),self.rows)
