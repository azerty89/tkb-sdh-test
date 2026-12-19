"""Shared TEST calendar for sessions served by this Streamlit instance."""
import sqlite3
import os
from pathlib import Path
from contextlib import closing
from uuid import uuid4
import streamlit as st
import versions

DB = Path.home() / ".tkb_sdh_test" / "schedule.sqlite3"


class Conflict(Exception):
    pass


class SyncError(OSError):
    pass


def diagnosis(error):
    if isinstance(error, ImportError):
        return "DB01 · Thiếu thư viện PostgreSQL. Kiểm tra cài đặt psycopg trên Streamlit."
    message = str(error).lower()
    for terms, label in [
        (("tenant or user not found",), "DB02 · Kiểm tra máy chủ và tên người dùng của Session pooler."),
        (("password authentication", "no password", "authentication failed"), "DB03 · Kiểm tra mật khẩu cơ sở dữ liệu trong Secrets."),
        (("invalid uri", "invalid percent", "invalid integer", "invalid connection"), "DB04 · Kiểm tra URI và mã hóa ký tự đặc biệt trong mật khẩu."),
        (("translate host", "resolve", "name or service", "getaddrinfo"), "DB05 · Không tìm thấy máy chủ. Kiểm tra địa chỉ Session pooler."),
        (("timeout", "timed out", "unreachable", "refused"), "DB06 · Không kết nối được máy chủ. Kiểm tra Session pooler, cổng 5432."),
        (("permission denied", "does not exist"), "DB07 · Kiểm tra dự án, bảng lịch và quyền truy cập."),
        (("ssl", "tls"), "DB08 · Không thiết lập được kết nối bảo mật."),
    ]:
        if any(term in message for term in terms):
            return label
    return "DB09 · PostgreSQL chưa phản hồi đúng. Thử lại hoặc kiểm tra cấu hình TEST."


def database_url():
    key = "TEST_SUPABASE_DB_URL"
    try:
        value = st.secrets.get(key, os.getenv(key))
    except FileNotFoundError:
        value = os.getenv(key)
    if isinstance(value, str):
        value = value.strip()
        if "[YOUR-PASSWORD]" in value:
            raise SyncError("DB04 · Chưa thay phần mật khẩu mẫu trong URI.")
    if value is not None and (not isinstance(value, str) or not value.startswith(("postgresql://", "postgres://"))):
        raise SyncError("DB04 · TEST_SUPABASE_DB_URL phải là URI bắt đầu bằng postgresql://")
    return value


def transact(source, expected=None, body=None):
    url = database_url()
    if url is not None:
        try:
            import pg_schedule
            return pg_schedule.transact(url, source, expected, body, Conflict)
        except Conflict:
            raise
        except Exception as error:
            raise SyncError(diagnosis(error)) from None
    DB.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with closing(sqlite3.connect(DB, timeout=3)) as con, con:
        con.execute("CREATE TABLE IF NOT EXISTS calendar (source TEXT PRIMARY KEY, rev TEXT, body TEXT)")
        if body is not None:
            con.execute("BEGIN IMMEDIATE")
        row = con.execute("SELECT rev,body FROM calendar WHERE source=?", (source,)).fetchone()
        rev, raw = row or ("", None)
        if body is not None:
            if expected != rev:
                raise Conflict
            rev, raw = uuid4().hex, body
            con.execute("INSERT OR REPLACE INTO calendar VALUES (?,?,?)", (source, rev, raw))
        return rev, raw


def pool_host():
    """Return only an allowlisted Singapore session endpoint, never userinfo."""
    import re
    try:
        url = database_url()
    except (ValueError, OSError):
        return None
    if not url:
        return None
    userinfo, sep, endpoint = url.rpartition("@")
    if not sep or not re.fullmatch(
        r"postgres(?:ql)?://(?:postgres|tkb_test_app)\.pnrdusrzufhjqptirxne:.+",
        userinfo,
    ):
        return None
    match = re.fullmatch(
        r"(aws-[0-9]{1,4}-ap-southeast-1\.pooler\.supabase\.com)(?::5432)?/postgres(?:\?sslmode=require)?",
        endpoint.lower(),
    )
    return match.group(1) if match else None


def show_host():
    host = pool_host()
    if host:
        st.caption("Session pooler · Host đã lưu trong Secrets · cổng 5432")
        st.code(host, language=None)
    else:
        st.caption("Chưa xác định được Host của Session pooler Singapore từ cấu hình hiện tại.")


def panel(base, admin):
    ss = st.session_state
    source = versions.stamp(base)
    try:
        remote = database_url() is not None
        rev, raw = transact(source)
        if admin:
            st.caption("Kho TEST · PostgreSQL / Supabase" if remote else "Kho TEST · SQLite tạm thời")
            if remote:
                with st.popover("Xem Host kết nối"):
                    show_host()
        if not admin or "shared_rev" not in ss:
            if raw is not None:
                state = versions.decode(raw, base)
                if not admin:
                    if st.button("Cập nhật lịch chung"):
                        st.rerun()
                    st.caption("Lịch TEST chung · " + rev[:8])
                    return state["changes"]
                ss.update(state)
            ss.shared_rev = rev
        if not admin:
            st.button("Cập nhật lịch chung")
            return []
        current = versions.current(base, ss)
        original = versions.encode(base, [], {}, set(), set(), {"courses": {}, "routes": {}})
        stale = ss.shared_rev != rev
        dirty = current != (raw or original)
        draft = bool(ss.get("calendar_draft"))
        with st.container(border=True):
            st.markdown("**Đồng bộ lịch TEST · " + (rev[:8] or "Lịch gốc") + "**")
            if remote:
                st.caption("Chỉ dữ liệu giả. Nếu kho mới trống, mở Phiên bản lịch để nhập bản JSON rồi lưu lên lịch chung.")
            else:
                st.caption("Chỉ dữ liệu giả. Kho chung có thể mất khi máy chủ khởi động lại. Hãy giữ bản JSON.")
            if stale:
                st.warning("Lịch chung đã thay đổi. Hãy sao lưu trước khi nhận lịch mới.")
            elif dirty:
                st.info("Thay đổi chỉ ở máy này cho đến khi anh lưu lên lịch chung.")
            else:
                st.success("Đã khớp lịch chung.")
            if draft:
                st.caption("Xử lý bản nháp trước khi đồng bộ.")
            check, publish = st.columns(2)
            if check.button("Kiểm tra cập nhật"):
                st.rerun()
            if publish.button("Lưu lên lịch chung", disabled=stale or draft or not dirty, type="primary"):
                if len(current.encode()) > versions.MAX:
                    st.error("Bản lịch quá lớn. Hãy xuất Excel.")
                    return ss.changes
                versions.decode(current, base)
                ss.shared_rev, _ = transact(source, ss.shared_rev, current)
                st.rerun()
            if stale:
                st.download_button("Tải lịch máy này trước khi nhận", current.encode(),
                                   "lich_may_TEST.json", "application/json", on_click="ignore")
                agree = st.checkbox("Thay lịch và đặt lại phiên TEST, kể cả công việc tạm", key="replace_"+rev)
                if st.button("Nhận lịch chung", disabled=draft or not agree, key="receive_"+rev):
                    if raw is not None:
                        versions.decode(raw, base)
                    role = ss.role
                    ss.clear()
                    ss.role = role
                    st.rerun()
        return ss.changes
    except Conflict:
        st.warning("Thiết bị khác vừa lưu. Thay đổi của anh vẫn còn trong phiên.")
    except (sqlite3.Error, OSError, ValueError, TypeError, KeyError, IndexError, OverflowError, RecursionError) as error:
        st.error("Chưa đồng bộ lịch chung.")
        if admin:
            st.caption(str(error) if isinstance(error, SyncError) else "DB10 · Không đọc được kho hoặc dữ liệu lịch TEST.")
            show_host()
            st.caption("Lịch đang xem có thể khác lịch chung. Giữ bản JSON trước khi tải lại trang.")
        if st.button("Kiểm tra cập nhật", key="retry_shared", type="primary"):
            st.rerun()
        if not admin:
            if st.button("Đăng xuất"):
                ss.clear()
                st.rerun()
            st.stop()
        ss.setdefault("shared_rev", None)
    return ss.changes
