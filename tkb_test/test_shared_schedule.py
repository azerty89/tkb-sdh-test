from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
import shared_schedule as shared
import test_site


class SharedTests(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        mock = patch.object(shared, "DB", Path(tmp.name)/"test.db")
        mock.start()
        self.addCleanup(mock.stop)

    def test_concurrent(self):
        def save(value):
            try:
                return shared.transact("test", "", value)
            except shared.Conflict:
                return None
        with ThreadPoolExecutor(2) as pool:
            results = list(pool.map(save, ["phone", "desktop"]))
        self.assertEqual(results.count(None), 1)
        self.assertIn(shared.transact("test"), results)
        self.assertEqual(shared.transact("other"), ("", None))

    def test_sessions(self):
        def session(view=False):
            case = test_site.SiteTests()
            case.setUp()
            if view:
                case.login(case.viewer, "Chỉ xem lịch")
            else:
                case.login(case.admin)
            return case
        phone, desktop = session(), session()
        import synthetic, changes
        lock = changes.identity(synthetic.schedule()[0][0])
        phone.app.session_state["locks"] = {lock}
        phone.app.run()
        phone.press("Lưu lên lịch chung")
        desktop.press("Kiểm tra cập nhật")
        self.assertTrue(next(b for b in desktop.app.button if b.label=="Lưu lên lịch chung").disabled)
        self.assertFalse(desktop.app.session_state["locks"])
        next(c for c in desktop.app.checkbox if c.label.startswith("Thay lịch")).check().run()
        desktop.press("Nhận lịch chung")
        self.assertEqual(desktop.app.session_state["locks"], {lock})
        self.assertEqual(session().app.session_state["locks"], {lock})
        self.assertFalse(any(b.label=="Lưu lên lịch chung" for b in session(True).app.button))
