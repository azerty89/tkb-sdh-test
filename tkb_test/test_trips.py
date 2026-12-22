from unittest import TestCase
from datetime import date
from synthetic import Row
import trip_solver as t

class TestTravel(TestCase):
    def setUp(self):
        self.rows=[Row(k,date(2027,1,d),"Sáng",1,"Chung","An","Phòng A",k,k,3,"LT") for k,d in zip("AB",[4,7])]
        self.plan=dict(courses={k:dict(start="2027-01-04",end="2027-01-31",weekday="SANG",sat="",location="X") for k in "AB"},blocked=[])
        self.cfg=dict(home="HN",cap=2,wait=0,span=5,minutes=480,fare=10,perday=2,routes={},sub=False)
    def test_merge(self):
        locked={t.key(self.rows[0])}
        result=t.solve(self.rows,self.plan,self.cfg,locked)
        best=result["Gom chuyến · CP-SAT"]
        self.assertIn(self.rows[0],best)
        self.assertFalse(t.validate(best,self.plan,self.cfg,self.rows,locked))
        self.assertEqual(t.metrics(best,self.plan,self.cfg)["Dự toán (đ)"],14)
        self.assertEqual(t.metrics(best,self.plan,self.cfg)["Chuyến nhiều môn"],1)
    def test_time(self):
        a,b=self.rows
        a=a._replace(shift="C1")
        b=b._replace(shift="C2",session_date=a.session_date)
        self.assertFalse(t.missing_time(self.plan,self.cfg,a,b))
        self.plan["courses"]["A"]["location"]="Y"
        self.assertTrue(t.missing_time(self.plan,self.cfg,a,b))
        self.plan["blocked"]=[["2027-01-04","2027-01-04","An","Chiều"]]
        self.assertFalse(t.free(self.plan,b))
    def test_locked(self):
        a,b=self.rows
        b=b._replace(session_date=a.session_date,room="B")
        rows=[a,b]
        fixed=set(map(t.key,rows))
        self.assertTrue(t.validate(rows,self.plan,self.cfg,rows,fixed))
        self.assertFalse(t.validate(rows,self.plan,self.cfg,rows,fixed,True))
        self.assertTrue(t.validate(rows,self.plan,self.cfg,rows,{t.key(a)},True))
        self.assertTrue(t.validate([a,a],self.plan,self.cfg,rows,fixed))
