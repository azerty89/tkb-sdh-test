import unittest
from datetime import timedelta
from synthetic import schedule
from rules import check,STOP,WARN,OFF
from batch import search,validate
from availability import options


class RulesTest(unittest.TestCase):
    def setUp(self):
        self.a,self.b=schedule()[0][:2]
        self.cfg={"courses":{},"routes":{}}

    def test_order(self):
        a,b=self.a,self.b
        self.cfg["courses"][a.schedule_id]=(STOP,OFF,None)
        late=a._replace(session_date=a.session_date+timedelta(days=1))
        self.assertTrue(check(late,[b],self.cfg)[0])
        self.assertFalse(check(late,[b._replace(group_label="2")],self.cfg)[0])
        self.assertTrue(check(late,[b._replace(group_label="Chung")],self.cfg)[0])
        later=b._replace(session_date=a.session_date+timedelta(days=2))
        wrong=b._replace(session_date=a.session_date,shift="Tối")
        plan,_=search({a:[late],b:[wrong,later]},0,policy=self.cfg)
        self.assertTrue((b,later) in plan)
        self.assertTrue(validate([a,b],[(a,late),(b,wrong)],(),(),self.cfg))

    def test_deadline(self):
        a=self.a
        self.cfg["courses"][a.schedule_id]=(OFF,STOP,a.session_date)
        self.assertFalse(check(a,[],self.cfg)[0])
        self.assertFalse(options([a],a,(),(),policy=self.cfg))
        self.cfg["courses"][a.schedule_id]=(OFF,WARN,a.session_date)
        new=options([a],a,(),(),policy=self.cfg)[0]
        errors,notes=check(new,[],self.cfg)
        self.assertTrue(notes and not errors)

    def test_route(self):
        a,b=self.a,self.b._replace(room="P02")
        self.assertTrue(check(a,[b],self.cfg)[1])
        self.cfg["routes"][b.room,a.room]=(121,STOP)
        self.assertFalse(check(b,[a],self.cfg)[0])
        self.cfg["routes"][a.room,b.room]=(120,STOP)
        self.assertEqual(check(a,[b],self.cfg),([],[]))
        self.cfg["routes"][a.room,b.room]=(121,STOP)
        self.assertTrue(check(b,[a],self.cfg)[0])
        self.assertTrue(check(a,[b],self.cfg)[0])
