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

    def sequence(self):
        a=self.rows[0]
        return [a._replace(stt=i,lecturer=p,session_date=date(2027,1,3+i))
                for i,p in enumerate(["An","Bình","An","Bình"],1)]

    def test_contiguous_teaching(self):
        rows=self.sequence()
        self.plan["courses"]["A"]["flex"]=[1,2,3,4]
        opt=t.solve(rows,self.plan,dict(self.cfg,continuous=True),set())["Dạy liên tục · CP-SAT"]
        self.assertEqual(t.continuity(rows,self.plan)["Lượt quay lại"],2)
        self.assertEqual(sum(t.continuity(opt,self.plan).values()),0)
        self.assertFalse(t.validate(opt,self.plan,self.cfg,rows,set()))
        self.assertEqual({t.key(x):x.lecturer for x in rows},{t.key(x):x.lecturer for x in opt})

    def test_order_lock_and_absence(self):
        rows=self.sequence()
        self.assertEqual(t.block_order(rows,self.plan,self.cfg,set()),rows)
        self.plan["courses"]["A"]["flex"]=[1,2,3,4]
        self.plan["blocked"]=[["2027-01-05","2027-01-05","An","Sáng"]]
        locked={t.key(rows[0])}
        opt=t.solve(rows,self.plan,dict(self.cfg,continuous=True),locked)["Dạy liên tục · CP-SAT"]
        self.assertIn(rows[0],opt)
        self.assertFalse(t.validate(opt,self.plan,self.cfg,rows,locked))
        self.assertTrue(all(t.free(self.plan,x) for x in opt))

    def test_parallel_groups_are_one_slot(self):
        a,b,_,_=self.sequence()
        b=b._replace(session_date=a.session_date,stt=a.stt,group_label="2",room="B")
        day2=date(2027,1,5)
        part=[a,b,a._replace(stt=2,session_date=day2),b._replace(stt=2,session_date=day2)]
        self.assertEqual(sum(t.continuity(part,self.plan).values()),0)

    def test_close_empty_days_without_reordering(self):
        a,b=self.rows
        b=b._replace(schedule_id="A",stt=2,cohort=a.cohort)
        result=t.compact_days([a,b],self.plan,self.cfg,{t.key(a)})
        self.assertEqual([x.session_date.day for x in result],[4,5])

    def manual(self):
        self.plan["courses"]["A"]["flex"]=[1,2,3,4]
        return dict(self.cfg,teacher_order=["Bình","An"],order_codes=["A"])

    def test_selected_reverse(self):
        rows=self.sequence()
        cfg=self.manual()
        for names in (["Bình","An"],["An","Bình"]):
            cfg["teacher_order"]=names
            result=t.solve(rows,self.plan,cfg,set())
            self.assertEqual(len(result),1)
            opt=next(iter(result.values()))
            self.assertEqual([x.lecturer for x in opt],[names[0]]*2+[names[1]]*2)
            self.assertFalse(t.validate(opt,self.plan,cfg,rows,set()))

    def test_order_locks_and_deadline(self):
        rows=self.sequence()
        cfg=self.manual()
        with self.assertRaises(t.OrderConflict):
            t.solve(rows,self.plan,cfg,{t.key(rows[0])})
        self.plan["courses"]["A"].update(strict=True,end="2027-01-06")
        with self.assertRaises(t.OrderConflict):
            t.solve(rows,self.plan,cfg,set())

    def test_order_respects_fixed_lessons(self):
        cfg=self.manual()
        self.plan["courses"]["A"]["flex"]=[]
        with self.assertRaises(t.OrderConflict):
            t.solve(self.sequence(),self.plan,cfg,set())

    def test_handover(self):
        cfg=self.manual()
        self.plan["courses"]["A"]["weekday"]="SANG+CHIEU"
        for same in (True,False):
            result=t.solve(self.sequence()[:2],self.plan,dict(cfg,next_day=not same),set())
            a,b=next(iter(result.values()))
            self.assertEqual(a.session_date==b.session_date,same)
            self.assertLessEqual(t.end(a),t.stamp(b))

    def test_combined_destination_and_other_course(self):
        cfg=self.manual()
        rows=self.sequence()+[self.rows[1]]
        result=next(iter(t.solve(rows,self.plan,cfg,{t.key(rows[-1])}).values()))
        self.assertIn(rows[-1],result)
        cfg.update(by_place=True,order_codes=["A","B"])
        self.plan["blocked"]=[["2027-01-04","2027-01-04","Bình","Sáng"]]
        result=next(iter(t.solve(rows,self.plan,cfg,set()).values()))
        self.assertEqual([x.lecturer for x in result],["Bình"]*2+["An"]*3)
        self.assertTrue(all(t.free(self.plan,x) for x in result))
