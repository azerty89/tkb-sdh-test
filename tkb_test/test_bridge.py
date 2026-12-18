from tkb_test import bridge,mail_sim
import unittest,json
from datetime import datetime

class BridgeTests(unittest.TestCase):
    def setUp(self):
        self.s=mail_sim.init()
        self.now=datetime(2027,3,15,8)
        mail_sim.approve(self.s,"TEST-01",self.now)
        self.obj={"mode":"TEST","run":"x","responses":[{"code":"TEST-01","kind":"complete","id":"abc"}]}

    def test_export(self):
        out=bridge.export(self.s,"x")
        self.assertNotIn("@",out)
        self.assertEqual(len(json.loads(out)["items"]),32)

    def test_replay(self):
        raw=json.dumps(self.obj)
        new,n=bridge.apply(self.s,"x",raw,self.now)
        self.assertEqual(n,1)
        self.assertEqual(bridge.apply(new,"x",raw,self.now)[1],0)
        self.assertEqual(new["tasks"]["TEST-01"]["status"],"received")

    def test_atomic(self):
        for extra in ({"run":"y"},{"mode":"LIVE"},{"address":"fake"},
                      {"responses":self.obj["responses"]+[{}]}):
            with self.assertRaises(ValueError):
                bridge.apply(self.s,"x",json.dumps(dict(self.obj,**extra)),self.now)
            self.assertEqual(self.s["tasks"]["TEST-01"]["status"],"sent")
