from streamlit.testing.v1 import AppTest
from pathlib import Path
from unittest.mock import patch
import secrets
import unittest

class SiteTests(unittest.TestCase):
    def setUp(self):
        self.app=AppTest.from_file(str(Path(__file__).with_name("site_test.py")),default_timeout=30)
        self.admin=secrets.token_hex(13)
        self.viewer=secrets.token_hex(13)
        self.app.secrets["TEST_ADMIN_PASSWORD"]=self.admin
        self.app.secrets["TEST_VIEWER_PASSWORD"]=self.viewer

    def press(self,label):
        next(b for b in self.app.button if b.label==label).click().run()
        self.assertFalse(self.app.exception)

    def login(self,pw,role="Giáo vụ"):
        self.app.run()
        self.app.selectbox[0].select(role)
        self.app.text_input[0].input(pw)
        self.press("Đăng nhập")

    def test_role(self):
        self.login(self.viewer,"Chỉ xem lịch")
        self.assertEqual(self.app.sidebar.radio[0].options,["Lịch giảng"])
        self.assertEqual(self.app.metric[1].value,"540")
        self.press("Đăng xuất")
        self.assertFalse(self.app.metric)

    def test_reject(self):
        self.login(self.viewer)
        self.assertTrue(self.app.error)
        self.assertFalse(self.app.metric)

    def test_closed(self):
        self.app.secrets["TEST_ADMIN_PASSWORD"]=self.viewer
        self.app.run()
        self.assertTrue(self.app.error)
        self.assertFalse(self.app.metric)

    def test_restore_and_stop(self):
        a=self.app
        self.login(self.admin)
        a.radio[0].set_value("Email & nhắc việc").run()
        self.press("Duyệt gửi mô phỏng")
        a.radio[0].set_value("Nhật ký & khôi phục").run()
        self.press("Tạo bản sao")
        a.radio[0].set_value("Email & nhắc việc").run()
        for _ in range(2):
            self.press("Sang ngày tiếp theo")
        self.assertEqual(a.metric[2].value,"1")
        self.press("Ghi nhận phản hồi")
        self.press("Sang ngày tiếp theo")
        self.assertEqual(a.metric[2].value,"1")
        a.radio[0].set_value("Nhật ký & khôi phục").run()
        self.press("Khôi phục bản sao")
        self.assertEqual(a.session_state["sim"]["tasks"]["TEST-01"]["status"],"sent")
        self.assertEqual(a.session_state["clock"].day,15)

    def test_stage_preview(self):
        self.login(self.admin)
        self.app.radio[0].set_value("Kiểm tra giao ca").run()
        self.assertTrue(self.app.error and self.app.warning)
        self.app.slider[0].set_value(50).run()
        self.assertTrue(self.app.success)
        self.app.radio[0].set_value("Xem mẫu GĐ2").run()
        self.assertFalse(self.app.exception)
        self.assertTrue(self.app.get("iframe") or self.app.get("html"))

    def test_dashboard(self):
        self.login(self.admin)
        a=self.app
        self.assertEqual(a.metric[0].value,"7")
        a.sidebar.radio[0].set_value("Công việc").run()
        a.text_input[0].input("Soát đề cương")
        self.press("Tạo công việc")
        self.assertIn("Soát đề cương",a.checkbox[0].label)
        a.checkbox[0].check().run()
        a.sidebar.radio[0].set_value("Tổng quan").run()
        self.assertEqual(a.metric[2].value,"3")
        a.sidebar.radio[0].set_value("Lịch giảng").run()
        for mode in ["Ngày","Tuần","Tháng","Danh sách"]:
            a.main.radio[0].set_value(mode).run()
            self.assertFalse(a.exception)
        self.assertEqual(len(a.dataframe[0].value),32)
        self.assertEqual(len(a.dataframe[1].value),540)

    def test_full_calendar(self):
        from synthetic import schedule,SHIFTS
        rows,_,errors=schedule()
        self.assertFalse(errors)
        self.assertEqual(len({(r.schedule_id,r.stt) for r in rows}),447)
        self.assertEqual(len({r.subject for r in rows}),14)
        self.assertEqual(sum(r.hours for r in rows),1344)
        self.assertEqual({r.shift for r in rows},set(SHIFTS))
        self.login(self.viewer,"Chỉ xem lịch")
        a=self.app
        a.selectbox[1].select("TEST-32").run()
        self.assertFalse(a.exception)
        part=[r for r in rows if r.schedule_id=="TEST-32"]
        self.assertEqual(a.date_input[0].value,part[0].session_date)
        a.main.radio[0].set_value("Danh sách").run()
        self.assertEqual(len(a.dataframe[1].value),len(part))

    def test_old_cache_is_ignored(self):
        with patch("streamlit.cache_data",side_effect=TypeError("obsolete row schema")):
            self.login(self.viewer,"Chỉ xem lịch")
            self.assertEqual(len(self.app.dataframe[0].value),32)
            self.assertEqual(self.app.metric[1].value,"540")

    def test_term(self):
        for pw,role in [(self.admin,"Giáo vụ"),(self.viewer,"Chỉ xem lịch")]:
            self.login(pw,role)
            a=self.app
            a.toggle[0].set_value(True).run()
            self.assertEqual(len(a.expander),32,(role,a.expander[0].label,a.exception))
            a.checkbox[0].check().run()
            self.assertFalse(a.exception)
            self.assertEqual(sum(e.proto.body.count('class="slot ') for e in a.get("html")),540)
            a.selectbox[0].select("TEST-32").run()
            self.assertEqual(len(a.expander),1)
            self.assertIn("TEST-32",a.expander[0].label)
            self.press("Đăng xuất")

    def test_revise(self):
        from datetime import timedelta
        from synthetic import schedule
        from changes import problems,apply_history
        rows=schedule()[0]
        old=rows[0]
        self.assertTrue(problems(rows,old,old._replace(shift="C1")))
        self.login(self.admin)
        a=self.app
        self.press("Đổi ngày hoặc ca")
        a.selectbox[0].select("TEST-13").run()
        a.selectbox[2].select("C1").run()
        self.press("Lưu nháp và kiểm tra")
        self.assertTrue(a.error)
        self.assertTrue(next(b for b in a.button if b.label=="Duyệt thử").disabled)
        self.press("Bỏ nháp")
        self.assertEqual(a.selectbox[2].value,"Sáng")
        new=next(r for r in (old._replace(session_date=old.session_date+timedelta(days=n))
                             for n in range(1,20)) if not problems(rows,old,r))
        a.date_input[0].set_value(new.session_date).run()
        self.press("Lưu nháp và kiểm tra")
        self.assertEqual(a.session_state["changes"],[])
        self.press("Duyệt thử")
        revised=apply_history(rows,a.session_state["changes"])
        self.assertIn(new,revised)
        self.assertNotIn(old,revised)
        self.assertEqual(len(revised),540)
        self.press("Hoàn tác lần gần nhất")
        self.assertEqual(a.session_state["changes"],[])

    def test_assign(self):
        from synthetic import schedule
        from changes import workload,problems,apply_history
        rows=schedule()[0]
        roster=sorted({r.lecturer for r in rows})
        stats=workload(rows,roster)
        self.assertEqual(len(stats),19)
        self.assertEqual(sum(s["Tổng giờ"] for s in stats),1344)
        self.assertTrue(all(s["Tổng giờ"]==s["TH"]+s["LT"]+s["Seminar"] for s in stats))
        old=rows[0]
        other=rows[1]._replace(shift=old.shift,lecturer="GV 02",room="P99",cohort="X")
        self.assertTrue(problems([old,other],old,old._replace(lecturer="GV 02")))
        self.login(self.admin)
        self.press("Phân công giảng dạy")
        self.press("Xem trước phân công")
        a=self.app
        old,new=a.session_state["calendar_draft"]
        self.assertNotEqual(old.lecturer,new.lecturer)
        self.press("Duyệt thử")
        edited=apply_history(rows,a.session_state["changes"])
        self.assertTrue(new in edited and old not in edited)
        self.assertEqual(sum(r.hours for r in edited),1344)
        self.press("Hoàn tác lần gần nhất")
        self.assertEqual(a.session_state["changes"],[])
        self.press("Đăng xuất")
        self.login(self.viewer,"Chỉ xem lịch")
        self.assertNotIn("Phân công giảng dạy",a.sidebar.radio[0].options)
        self.assertFalse(any(b.label=="Phân công giảng dạy" for b in a.button))

    def test_reports(self):
        self.login(self.admin)
        self.press("Phân công giảng dạy")
        self.press("Xem trước phân công")
        self.app.sidebar.radio[0].set_value("Tổng quan").run()
        self.press("Báo cáo & xuất lịch")
        a=self.app
        self.assertEqual(len(a.get("download_button")),2)
        self.assertTrue(a.warning)
        self.assertFalse(a.session_state["changes"])
        self.assertEqual(a.metric[1].value,"540")
        a.selectbox[0].select("TEST-01").run()
        a.selectbox[1].select("Lớp 02").run()
        self.assertTrue(a.info)
        self.assertFalse(a.get("download_button"))
        self.press("Đăng xuất")
        self.login(self.viewer,"Chỉ xem lịch")
        self.assertNotIn("Báo cáo & xuất lịch",a.sidebar.radio[0].options)

    def test_planner(self):
        from datetime import date
        self.login(self.admin)
        self.press("Xếp lại lịch")
        a=self.app
        a.date_input[0].set_value(date(2027,3,8)).run()
        self.press("Thêm lịch bận")
        self.assertEqual(a.metric[1].value,"3")
        self.press("Khóa buổi này")
        self.assertEqual(a.metric[2].value,"1")
        self.assertFalse(any(b.label=="Xem trước phương án" for b in a.button))
        self.press("Mở khóa buổi này")
        self.press("Xem trước phương án")
        self.assertEqual(a.session_state["changes"],[])
        self.press("Duyệt thử")
        self.assertEqual(a.metric[1].value,"2")
        self.assertTrue(next(b for b in a.button if b.label=="Hoàn tác lần gần nhất").disabled)
        self.press("Xóa · GV 01 · 08/03/2027 · Cả ngày")
        self.press("Hoàn tác lần gần nhất")
        self.assertEqual(a.session_state["changes"],[])
        self.press("Đăng xuất")
        self.login(self.viewer,"Chỉ xem lịch")
        self.assertNotIn("Xếp lại lịch",a.sidebar.radio[0].options)

    def test_bounds(self):
        from synthetic import schedule
        from changes import identity,problems
        from availability import ALL,options,busy_at
        rows=schedule()[0]
        old=rows[0]
        new=old._replace(shift="Tối")
        lock={identity(old)}
        self.assertTrue(problems(rows,old,new,(),lock))
        self.assertTrue(problems(rows,old,old._replace(lecturer="GV 02"),(),lock))
        self.assertFalse(options(rows,old,(),lock))
        block={(old.lecturer,old.session_date,"Chiều")}
        self.assertTrue(busy_at(new,block))
        self.assertFalse(busy_at(old._replace(shift="C2"),{(old.lecturer,old.session_date,"C1")}))
        self.assertFalse(options(rows,old,{(old.lecturer,old.session_date,ALL)},(),0,False))
        self.assertTrue(all(not problems(rows,old,r,block) for r in options(rows,old,block,(),14,False)))

    def test_draft_rechecked(self):
        self.login(self.admin)
        a=self.app
        self.press("Xếp lại lịch")
        self.press("Xem trước phương án")
        _,next_row=a.session_state["calendar_draft"]
        a.selectbox[0].select(next_row.lecturer).run()
        a.date_input[0].set_value(next_row.session_date).run()
        self.press("Thêm lịch bận")
        self.assertTrue(next(b for b in a.button if b.label=="Duyệt thử").disabled)
        self.assertFalse(a.session_state["changes"])
        self.press("Bỏ nháp")

    def test_batch(self):
        from datetime import date
        from synthetic import schedule
        from changes import apply_history
        self.login(self.admin)
        self.press("Xếp lại lịch")
        a=self.app
        a.date_input[0].set_value(date(2027,3,8)).run()
        self.press("Thêm lịch bận")
        a.toggle[0].set_value(True).run()
        self.press("So sánh 3 phương án")
        self.assertFalse(a.session_state["changes"])
        self.press("Duyệt nhóm 3 buổi")
        self.assertEqual(len(a.session_state["changes"]),3)
        revised=apply_history(schedule()[0],a.session_state["changes"])
        self.assertEqual(len(revised),540)
        self.assertEqual(sum(r.hours for r in revised),1344)
        self.assertEqual(a.metric[1].value,"0")
        self.assertTrue(next(b for b in a.button if b.label=="Hoàn tác lần gần nhất").disabled)
        self.press("Xóa · GV 01 · 08/03/2027 · Cả ngày")
        self.press("Hoàn tác lần gần nhất")
        self.assertFalse(a.session_state["changes"])
        self.assertFalse(a.session_state["batch_sizes"])

    def test_rule_entry(self):
        from datetime import date
        self.login(self.admin)
        self.press("Quy tắc xếp lịch")
        a=self.app
        a.selectbox[1].select("Chặn duyệt")
        a.selectbox[2].select("Cảnh báo")
        a.date_input[0].set_value(date(2027,3,10))
        self.press("Lưu quy tắc học phần")
        self.assertEqual(a.session_state["policy"]["courses"]["TEST-01"],("Chặn duyệt","Cảnh báo",date(2027,3,10)))
        a.number_input[0].set_value(45)
        self.press("Lưu tuyến")
        self.assertEqual(a.session_state["policy"]["routes"][("P01","P02")],(45,"Cảnh báo"))
        self.press("Đăng xuất")
        self.login(self.viewer,"Chỉ xem lịch")
        self.assertNotIn("Quy tắc xếp lịch",a.sidebar.radio[0].options)

    def test_catalog(self):
        self.login(self.admin)
        self.press("Danh mục & nhập Excel")
        a=self.app
        self.assertEqual(len(a.dataframe[0].value),540)
        a.main.radio[0].set_value("Nhập Excel").run()
        self.assertFalse(a.exception)
        self.assertEqual(len(a.get("download_button")),1)
        a.main.radio[0].set_value("Đổi GV trực tiếp").run()
        a.multiselect[0].set_value([0,1]).run()
        a.selectbox[-1].select("GV 19").run()
        self.press("Duyệt phân công TEST")
        self.assertEqual(len(a.session_state["changes"]),2)
        a.sidebar.radio[0].set_value("Điều chỉnh lịch").run()
        self.press("Hoàn tác lần gần nhất")
        self.assertFalse(a.session_state["changes"])
        self.press("Đăng xuất")
        self.login(self.viewer,"Chỉ xem lịch")
        self.assertNotIn("Danh mục & nhập Excel",a.sidebar.radio[0].options)

    def test_versions(self):
        self.login(self.admin)
        a=self.app
        self.press("Phân công giảng dạy")
        self.press("Xem trước phân công")
        self.press("Duyệt thử")
        a.sidebar.radio[0].set_value("Phiên bản lịch").run()
        self.press("Xem trước lịch gốc")
        self.assertEqual(len(a.session_state["changes"]),1)
        self.press("Khôi phục bản đã xem")
        self.assertFalse(a.session_state["changes"])
        self.press("Xem bản trước khôi phục")
        self.press("Khôi phục bản đã xem")
        self.assertEqual(len(a.session_state["changes"]),1)
        self.press("Đăng xuất")
        self.login(self.viewer,"Chỉ xem lịch")
        self.assertNotIn("Phiên bản lịch",a.sidebar.radio[0].options)
