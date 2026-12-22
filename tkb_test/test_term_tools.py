from unittest import TestCase
from datetime import date
from synthetic import Row
from term_tools import check
from terms import encode,decode
from io import BytesIO
import reports
from docx import Document

class TermEdit(TestCase):
    def setUp(self):
        self.a=Row("A",date(2026,9,8),"Sáng",1,"Chung","An","P","M","L",3,"LT")
        self.b=self.a._replace(shift="Chiều",stt=2)
    def test_conflicts(self):
        a,b=self.a,self.b
        self.assertTrue(check([a,b],a,a._replace(shift="Chiều"),{}))
        self.assertTrue(check([a,b],a,a._replace(shift="Tối"),{}))
        self.assertFalse(check([a,b],a,a._replace(room="P2"),{}))
        self.assertEqual(decode(encode([a,b])),[a,b])
    def test_eligible(self):
        a=self.a
        p=dict(courses={"A":dict(start="2026-09-01",weekday="SANG")},pools={"A":{"1":["An","Anh"]}})
        self.assertTrue(check([a],a,a._replace(lecturer="Nam"),p))
        self.assertFalse(check([a],a,a._replace(lecturer="Anh"),p))
    def test_export(self):
        doc=Document(BytesIO(reports.word([self.a,self.b],"#1 · TEST")))
        self.assertTrue(any("#1" in p.text for p in doc.paragraphs))
        self.assertEqual(len(doc.tables[0].rows),3)
    def test_hup(self):
        from hup_form import form_bytes
        from zipfile import ZipFile
        data=form_bytes([self.a,self.b],{"courses":{"A":{"titles":{"1":"Bài thử & thực hành"},"credits":2}}},"#1")
        doc=Document(BytesIO(data))
        self.assertEqual(sum(len(t.rows)-2 for t in doc.tables if len(t.columns)==7),2)
        xml=ZipFile(BytesIO(data)).read("word/document.xml").decode()
        for item in ("Mẫu 1.1","KẾ HOẠCH GIẢNG DẠY","LỊCH GIẢNG DẠY CHI TIẾT","Bài thử &amp; thực hành","Trưởng Khoa"):
            self.assertIn(item,xml)
