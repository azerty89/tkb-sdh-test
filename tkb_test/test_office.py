import unittest
from datetime import date,timedelta
from types import SimpleNamespace as NS
from unittest.mock import patch
import office_test_ui as o

class Office(unittest.TestCase):
    def test_roles(self):
        a,b="a"*15,"b"*15
        self.assertFalse(o.accounts({"A":a},{"GV 01":a,"GV 02":b},[b]))
        users=o.accounts({},{"GV 01":a},[])
        self.assertIsNone(o.identify("Giáo vụ",a,users))
        self.assertEqual(o.identify("Giảng viên",a,users),"GV 01")

    def test_queue(self):
        d=date(2027,3,1)
        r=NS(session_date=d,schedule_id="TEST-01",shift="S",room="P",lecturer="A")
        self.assertEqual(len(list(o.reminders([r,r],{},d-timedelta(days=1)))),1)
        items=o.defaults([r])
        self.assertEqual(items["grade"]["due"],"2027-03-15")
        for state,count in [("revise",5),("received",4),("accepted",4)]:
            items["outline"]["state"]=state
            self.assertEqual(len(list(o.reminders([],{"TEST-01":{"items":items}},date(2027,4,1)))),count)

    def test_writes(self):
        ss=NS(role="Giảng viên",local_files=[dict(code="TEST-01",rev=0)])
        with patch.object(o.st,"session_state",ss),patch.object(o.store,"use_bridge",return_value=False):
            with self.assertRaises(ValueError):o.save("TEST-01",0,{},"QA")
            ss.role="Giáo vụ"
            o.save("TEST-01",0,{},"QA")
            with self.assertRaises(o.store.Conflict):o.save("TEST-01",0,{},"QA")
