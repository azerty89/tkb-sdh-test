import unittest
from io import BytesIO
from openpyxl import load_workbook
from synthetic import schedule
from catalog import template,parse,inspect_plan,identity


class ImportTest(unittest.TestCase):
    def setUp(self):
        self.rows=schedule()[0]
        self.staff=sorted({r.lecturer for r in self.rows})
        self.raw=template(self.rows,self.staff)

    def test_swap(self):
        self.assertEqual(parse(self.raw,self.rows,self.staff),([],[]))
        book=load_workbook(BytesIO(self.raw))
        s=book.active
        s["L6"],s["L7"]=s["K7"].value,s["K6"].value
        changed=BytesIO()
        book.save(changed)
        plan,errors=parse(changed.getvalue(),self.rows,self.staff)
        self.assertFalse(errors)
        self.assertEqual(len(plan),2)
        self.assertFalse(inspect_plan(self.rows,plan,(),(),None))
        self.assertTrue(inspect_plan(self.rows,plan[:1],(),(),None))
        self.assertTrue(inspect_plan(self.rows,plan,(),{identity(plan[0][0])},None))

    def test_invalid(self):
        book=load_workbook(BytesIO(self.raw))
        s=book.active
        s["L2"]="=1"
        s["B3"]="X"
        s.delete_rows(4)
        bad=BytesIO()
        book.save(bad)
        plan,errors=parse(bad.getvalue(),self.rows,self.staff)
        self.assertFalse(plan)
        self.assertGreaterEqual(len(errors),3)
        self.assertTrue(parse(b"broken",self.rows,self.staff)[1])
