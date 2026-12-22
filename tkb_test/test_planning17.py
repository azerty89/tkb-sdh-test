from unittest import TestCase
from datetime import date
import json
import planning17 as pl
import trip_solver as ts
import intake,terms
from test_intake import fixture
from synthetic import Row

class Planning(TestCase):
    def setUp(self):
        self.r=Row("A",date(2027,1,4),"Sáng",1,"1","A","P","M","L",2,"TH")
        self.p=dict(courses={"A":dict(start="2027-01-04",end="2027-01-09",days=[0,1,5],weekday="SANG+CHIEU",sat="C1+C2",strict=True,location="TN")},blocked=[],pools={"A":{"1":["A","B"]}})
        self.cfg=dict(home="HN",wait=0,span=5,cap=2,minutes=480,routes={},fare=0,perday=0,sub=True)
    def test_unplaced(self):
        rows,p=intake.read(fixture(),prepare=True)
        self.assertTrue(rows)
        self.assertTrue(all(not x.shift and not x.session_date for x in rows))
        json.dumps([rows,p])
        self.assertTrue(all(x.session_date for x in pl.prepare(rows,p,set())))
    def test_locked_lecturer(self):
        self.p["assignments"]={"A":{"1/1":dict(main="B",others=["A"],locked=True)}}
        self.assertEqual(ts.pool(self.p,self.r),["B"])
        self.assertEqual(pl.prepare([self.r],self.p,set())[0].lecturer,"B")
        self.assertEqual(pl.prepare([self.r],self.p,{ts.key(self.r)})[0],self.r)
        self.assertEqual(self.r.lecturer,"A")
    def test_days(self):
        for day,expected in [(2,[]),(4,["Sáng","Chiều"]),(6,[]),(9,["C1","C2"]),(10,[]),(11,[])]:
            self.assertEqual(ts.slots(self.p,self.r,date(2027,1,day)),expected)
    def test_attendance(self):
        self.assertTrue(pl.protect([self.r],[self.r._replace(room="Q")],{"A":{"attendance":{"1/1":[]}}}))
    def test_exam(self):
        items={"A":{"exam":dict(day="2027-01-05",room="P",shift="C1",watch="X")}}
        new=self.r._replace(session_date=date(2027,1,5),shift="Chiều")
        self.assertTrue(pl.protect([self.r],[new],items))
        self.p["_exams"]=pl.exam_map(items,[self.r])
        self.assertFalse(ts.free(self.p,new))
        self.assertFalse(ts.free(self.p,new._replace(schedule_id="B",cohort="L2")))
    def test_group_hours(self):
        b=self.r._replace(group_label="2",room="Q")
        out=ts.seed([self.r,b],self.p,dict(self.cfg,sub=False),set())
        self.assertEqual(len(out),2)
        self.assertNotEqual(out[0].shift,out[1].shift)
        self.assertFalse(list(terms.collisions(out)))
    def test_fallback(self):
        self.p["courses"]["A"].update(end="2027-01-04",weekday="SANG")
        rows=[self.r,self.r._replace(stt=2)]
        self.assertFalse(ts.solve(rows,self.p,self.cfg,set()))
    def test_one_sheet(self):
        p=pl.init_plan([self.r],{})
        self.assertTrue(p["single"])
        self.assertEqual(p["pools"]["A"]["1"],["A"])
    def test_scope(self):
        b=self.r._replace(schedule_id="B",room="Q",cohort="L2",lecturer="C")
        self.p["courses"]["B"]=dict(self.p["courses"]["A"])
        out=ts.solve([self.r,b],self.p,self.cfg,{ts.key(b)})
        self.assertTrue(out)
        self.assertTrue(all(b in v for v in out.values()))
