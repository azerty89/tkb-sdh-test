import unittest
from datetime import date,timedelta
import terms,synthetic
from io import BytesIO
from openpyxl import load_workbook

def sample(n):
    return [synthetic.Row(f"HP-{i}-A",date(2028,1,2)+timedelta(days=i),"Sáng",1,"Chung","Giảng viên A","Phòng A",f"Môn {i}","Lớp A",3,"LT") for i in range(n)]

class Terms(unittest.TestCase):
    def test_sizes(self):
        for n in (1,7,33,120,540):
            r=sample(n)
            self.assertEqual(terms.parse(terms.workbook(r)),r)
            self.assertEqual(terms.decode(terms.encode(r)),r)
            self.assertIn("Phòng A",terms.ui.cards(r))
    def test_old(self):
        r=synthetic.schedule()[0]
        self.assertEqual(set(terms.parse(terms.workbook(r))),set(r))
    def test_invalid(self):
        r=sample(1)[0]
        for rows in ([],[r,r],[r,r._replace(stt=2,subject="Other")],[r._replace(room="=1+2")],[r._replace(shift="X")],[r._replace(hours=0)]):
            with self.assertRaises(ValueError):terms.parse(terms.workbook(rows))
    def test_clash(self):
        a,b=sample(2)
        self.assertEqual(len(list(terms.collisions([a,b._replace(session_date=a.session_date)]))),3)
