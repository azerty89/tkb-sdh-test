import unittest,json
from datetime import date
from io import BytesIO
from openpyxl import Workbook
import intake,terms

def fixture():
    wb=Workbook()
    wb.remove(wb.active)
    a,b,c,d=[wb.create_sheet(k) for k in intake.SHEETS]
    for n,key in enumerate(("A","B","C"),5):
        for col,v in {2:key,3:"A" if key=="B" else None,4:"Lớp "+key,7:"Môn",8:18,9:2,18:date(2027,1,1),19:"08/01/2027"}.items():a.cell(n,col,v)
        b.cell(n+1,1,"=A1")
        if key!="C":b.cell(n+1,7,"SANG+CHIEU")
    b.cell(52,1,"PHẦN B.")
    for col,v in {1:"A",3:1,5:"TH",6:2,7:"Tách theo số tổ",8:"GV A",9:"GV B",13:"P1 & P2"}.items():b.cell(54,col,v)
    for i in [5,6]:
        c.cell(i,1,i)
        c.cell(i,2,"GV "+("A" if i==5 else "B"))
        c.cell(i,3,"hidden@example.org")
    d.cell(5,1,date(2027,1,1))
    d.cell(5,3,"Tất cả (Ngày lễ)")
    return wb

class Intake(unittest.TestCase):
    def test_inherit(self):
        out=BytesIO()
        fixture().save(out)
        rows,plan=terms.inspect_excel(out.getvalue())
        self.assertEqual(len(rows),4)
        self.assertEqual(plan["inherited"],1)
        self.assertTrue(plan["courses"]["C"]["reason"])
        self.assertNotIn("example.org",json.dumps([terms.encode(rows),plan]))
        self.assertEqual(min(r.session_date for r in rows),date(2027,1,4))
        self.assertFalse(list(terms.collisions(rows)))
    def test_duplicate(self):
        wb=fixture()
        wb.worksheets[0]["B6"]="A"
        with self.assertRaises(ValueError):intake.read(wb)
    def test_unknown_teacher(self):
        wb=fixture()
        wb.worksheets[1]["H54"]="Other"
        with self.assertRaises(ValueError):intake.read(wb)
