from datetime import timedelta
import unittest
from synthetic import schedule
from batch import search,validate,proposals
from changes import identity

class BatchTest(unittest.TestCase):
    def setUp(self):
        self.rows=schedule()[0]
        self.a,self.b=self.rows[:2]

    def test_profiles(self):
        a=self.a._replace(session_date=self.a.session_date+timedelta(days=10))
        near=a._replace(shift="Tối")
        same=a._replace(session_date=a.session_date+timedelta(days=1))
        early=a._replace(session_date=a.session_date-timedelta(days=3))
        domain={a:[near,same,early]}
        self.assertEqual(search(domain,0)[0][0][1],near)
        self.assertEqual(search(domain,1)[0][0][1],same)
        self.assertEqual(search({a:[same,early]},2)[0][0][1],early)
        self.assertTrue(search(domain,0,limit=0)[1])

    def test_mutual(self):
        a,b=self.a,self.b
        day=a.session_date+timedelta(days=1)
        x=a._replace(session_date=day,shift="Chiều")
        y=b._replace(session_date=day,shift="Tối")
        self.assertTrue(validate([a,b],[(a,x),(b,y)],(),()))
        self.assertFalse(search({a:[x],b:[y]},0)[0])
        z=b._replace(session_date=day,shift="Sáng")
        plan,_=search({a:[x],b:[y,z]},0)
        self.assertEqual(len(plan),2)
        self.assertFalse(validate([a,b],plan,(),()))
        self.assertTrue(validate([a,b],plan,(),{identity(b)}))
        self.assertTrue(validate([a,b],plan,{(a.lecturer,day,"Cả ngày")},()))

    def test_impossible(self):
        plans,missing,_=proposals(self.rows,[self.a,self.b],(),{identity(self.a)},14,False,False)
        self.assertFalse(plans)
        self.assertEqual(len(missing),1)
