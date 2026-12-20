import unittest
from datetime import date
import academic_test as a
from synthetic import schedule
class Academic(unittest.TestCase):
    def setUp(self):
        self.rows=schedule()[0]
    def test_overlap(self):
        self.assertFalse(a.overlap("C1","C2"))
        self.assertTrue(a.overlap("C2","Chiều"))
    def test_conflict(self):
        r=self.rows[0]
        exam=dict(day=r.session_date.isoformat(),room=r.room,watch="x",shift=r.shift)
        self.assertTrue(a.clash(self.rows,{},"TEST-02",exam))
        exam["day"]="2029-01-02"
        self.assertFalse(a.clash(self.rows,{},"TEST-02",exam))
        self.assertEqual(a.clash(self.rows,{"TEST-01":{"exam":exam}},"TEST-02",exam),"TEST-01")
    def test_hours(self):
        stats=a.workload(self.rows)
        self.assertEqual(sum(x["Buổi theo tổ"] for x in stats),540)
        self.assertEqual(sum(x["Giờ theo tổ"] for x in stats),sum(r.hours for r in self.rows))
    def test_summary(self):
        labels={r.schedule_id:r.subject for r in self.rows}
        files={k:dict(items=a.office.defaults([r for r in self.rows if r.schedule_id==k])) for k in labels}
        report=a.progress(self.rows,files,labels,{},date(2029,1,1))
        self.assertEqual(len(report),32)
        self.assertEqual(sum(r["Quá hạn"] for r in report),160)
