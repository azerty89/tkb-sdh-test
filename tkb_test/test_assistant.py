import unittest,json
from datetime import date
import assistant_test as h
import synthetic,versions
import test_site
class Lookup(unittest.TestCase):
    def setUp(self):
        self.rows=synthetic.schedule()[0]
        self.files={k:dict(items=h.office.defaults([r for r in self.rows if r.schedule_id==k])) for k in {r.schedule_id for r in self.rows}}
    def ask(self,q):
        return h.answer(q,self.rows,self.files,{},date(2027,3,15))[1]
    def test_examples(self):
        for q in h.EXAMPLES:self.assertTrue(self.ask(q))
        self.assertEqual(len(self.ask("mon nao chua xep thi")),32)
        self.assertEqual(self.ask("hom nay"),self.ask("Lịch ngày 15/03/2027"))
    def test_refusal(self):
        for q in ["đổi lịch","gửi mail","lịch TEST-99","ngày 31/02/2027"]:
            with self.assertRaises(ValueError):self.ask(q)
    def test_recovery(self):
        raw=versions.encode(self.rows,[],{},set(),set(),{"courses":{},"routes":{}})
        buf=h.pack(raw,self.files,{"items":{}})
        self.assertEqual(set(h.rehearse(buf,self.rows)),set(self.rows))
        obj=json.loads(buf)
        obj["documents"].pop("TEST-01")
        with self.assertRaises(ValueError):h.rehearse(json.dumps(obj),self.rows)
    def test_app(self):
        site=test_site.SiteTests()
        site.setUp()
        site.login(site.admin)
        for p in h.PAGES:
            app=site.app.sidebar.radio[0].set_value(p).run()
            self.assertFalse(app.exception or app.error)
            self.assertEqual(app.title[0].value,p)
        self.assertTrue(app.success)
