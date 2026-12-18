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
        self.assertEqual(a.metric[0].value,"16")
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
        self.assertEqual(len(a.dataframe[0].value),540)
