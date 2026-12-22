from unittest import TestCase
from datetime import date
from synthetic import Row
import course_grid as g
class GridTest(TestCase):
    def setUp(self):
        self.a=Row('DUE',date(2027,1,4),'Sáng',1,'Chung','A','P','DUE','L',2,'LT')
        self.b=self.a._replace(stt=2,shift='Chiều')
        self.part=[self.a,self.b]
        self.other=self.a._replace(schedule_id='X',cohort='Y',room='Q',lecturer='B')
        self.rows=self.part+[self.other]
    def test_edit(self):
        data=g.grid(self.part,{})
        data[0]['Ca']='Ca 1'
        data[1]['Ca']='Ca 2'
        edits=g.decode(self.part,data,['A'])
        after,diff,errors=g.review(self.rows,self.part,edits,{},False)
        self.assertFalse(errors)
        self.assertIn(self.other,after)
        self.assertEqual(len(diff),2)
        data[0]['Ca']='Chiều'
        self.assertTrue(g.review(self.rows,self.part,g.decode(self.part,data,['A']),{},False)[2])
    def test_roster(self):
        self.assertEqual(g.names(self.rows,dict(roster=['C'])),['A','B','C'])
        self.assertTrue(g.review(self.rows,self.part,[self.a._replace(lecturer='B'),self.b],{},False)[2])
        self.assertRaises(ValueError,g.decode,self.part,g.grid(self.part,{}),['C'])
    def test_sat(self):
        info=dict(start='2027-01-01',weekday=g.rule(['Sáng','Chiều']),sat='')
        plan=dict(courses={'DUE':info})
        d=date(2027,1,9)
        self.assertFalse(g.ts.slots(plan,self.a,d))
        info['sat']=g.rule(['C1','C2'])
        self.assertEqual(g.ts.slots(plan,self.a,d),['C1','C2'])
        self.assertFalse(g.ts.slots(plan,self.a,date(2027,1,10)))
    def test_same_teacher_two_groups(self):
        import terms
        a=self.a._replace(group_label="1",shift="Chiều")
        b=a._replace(group_label="2",room="Q",lecturer="B",shift="C1")
        for shift in ("C1","C2","Chiều","Sáng"):
            edit=b._replace(lecturer="A",shift=shift)
            after,_,errors=g.review([a,b],[a,b],[a,edit],{},False)
            self.assertEqual(bool(errors),shift!="Sáng")
            self.assertEqual(bool(list(terms.collisions(after))),shift!="Sáng")
