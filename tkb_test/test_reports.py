from io import BytesIO
import unittest
from docx import Document
from openpyxl import load_workbook
from synthetic import schedule
from reports import excel,word,select,grouped,line,summary


class ReportTest(unittest.TestCase):
    def test_excel(self):
        rows=schedule()[0]
        book=load_workbook(BytesIO(excel(rows,"Toàn học kỳ")))
        self.assertEqual(len(book.worksheets),3)
        detail,teachers,courses=book.worksheets
        self.assertEqual(detail.max_row,544)
        for entry,r in zip(detail.iter_rows(min_row=5,values_only=True),rows):
            self.assertEqual(entry[:3],(r.schedule_id,r.subject,r.cohort))
            self.assertEqual(entry[3].date(),r.session_date)
            self.assertEqual(entry[4:],line(r)[1:])
        for sheet,field,n in [(teachers,"lecturer",19),(courses,"schedule_id",32)]:
            values=list(sheet.iter_rows(min_row=5,values_only=True))
            self.assertEqual(len(values),n)
            self.assertEqual(sum(x[-1] for x in values),1344)
            for x in values:
                part=[r for r in rows if getattr(r,field)==x[0]]
                self.assertEqual(x[-5:],summary(part))
                self.assertEqual(sum(x[-4:-1]),x[-1])

    def test_word(self):
        rows=schedule()[0]
        doc=Document(BytesIO(word(rows,"Toàn học kỳ")))
        headings=[p for p in doc.paragraphs if p.style.name=="Heading 1"]
        self.assertEqual(len(headings),len(doc.tables))
        self.assertTrue(all(p.paragraph_format.page_break_before for p in headings[1:]))
        items=[]
        for h,t in zip(headings,doc.tables):
            self.assertLessEqual(len(t.rows),19)
            for row in t.rows[1:]:
                items.append((h.text.split()[0],*[c.text for c in row.cells]))
        self.assertEqual(len(items),540)
        expected=[(r.schedule_id,r.session_date.strftime("%d/%m/%Y"),*map(str,line(r)[1:])) for r in rows]
        self.assertCountEqual(items,expected)

    def test_changed(self):
        rows=schedule()[0]
        r=rows[0]._replace(lecturer="GV 99")
        rows[0]=r
        part=select(rows,r.schedule_id,r.cohort,r.lecturer)
        self.assertEqual(part,[r])
        self.assertEqual(load_workbook(BytesIO(excel(part,"GV 99"))).worksheets[1]["A5"].value,"GV 99")
        self.assertEqual(Document(BytesIO(word(part,"GV 99"))).tables[0].cell(1,7).text,"GV 99")
