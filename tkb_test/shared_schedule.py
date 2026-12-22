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


def use_bridge():
    try:
        return database_url() is not None
    except SyncError:
        return True


SOURCE = "6665071528634c39"
ENDPOINT = "https://pnrdusrzufhjqptirxne.supabase.co/functions/v1/tkb-calendar-v1"


def server_key():
    """Rebuild the server identity after cold starts. Never persist key material."""
    import json
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from cryptography.hazmat.primitives.kdf.scrypt import Scrypt
    try:
        admin = st.secrets.get("TEST_ADMIN_PASSWORD") or os.getenv("TEST_ADMIN_PASSWORD")
    except FileNotFoundError:
        admin = os.getenv("TEST_ADMIN_PASSWORD")
    url = database_url()
    if not url or not isinstance(admin, str) or len(admin) < 12:
        raise SyncError("Thiếu cấu hình máy chủ TEST.")
    material = json.dumps([url, admin], separators=(",", ":")).encode()
    seed = Scrypt(salt=b"tkb-calendar-v1:pnrdusrzufhjqptirxne:ed25519:20261219",
                  length=32, n=2**16, r=8, p=2).derive(material)
    return Ed25519PrivateKey.from_private_bytes(seed)


def public_id():
    import base64
    return base64.b64encode(server_key().public_key().public_bytes_raw()).decode()


def signed_calendar(expected=None, body=None, verify=False, history=None):
    if isinstance(history,dict) and str(history.get("op","")).startswith("term_") and history["op"]!="term_head" and st.session_state.get("role")!="Giáo vụ":
        raise SyncError
    if st.session_state.get("term_origin") and history=="ops_log":
        return signed_calendar(history=dict(op="term_log",base=st.session_state.term_rev))
    if st.session_state.get("term_origin") and history in ("operations","course_files"):
        data=signed_calendar(history=dict(op="term_data",base=st.session_state.term_rev))["items"]
        if history=="operations":return next(r for r in data if r["code"]=="@ops")
        return [r for r in data if r["code"]!="@ops"]
    if st.session_state.get("term_origin") and isinstance(history,dict) and history.get("op") in ("save_ops","save_files"):
        history=dict(history,op="term_save",code=history.get("code","@ops"),base=st.session_state.term_rev)
        if st.session_state.get("role")!="Giáo vụ":raise SyncError
    import json, time, base64
    from urllib.request import Request, build_opener, HTTPRedirectHandler
    from urllib.error import HTTPError

    class NoRedirect(HTTPRedirectHandler):
        def redirect_request(self, *args):
            return None

    try:
        payload = json.dumps(dict(scope="tkb-calendar-v1", source=SOURCE,
            ts=int(time.time()), nonce=uuid4().hex, expected=expected,
            body=body, verify=verify, history=history,
            actor=st.session_state.get("audit_actor") if body is not None else None), ensure_ascii=False).encode()
        sig = base64.b64encode(server_key().sign(payload)).decode()
        req = Request(ENDPOINT, data=payload, headers={
            "Content-Type":"application/json", "X-TKB-Signature":sig})
        with build_opener(NoRedirect).open(req, timeout=12) as response:
            result = json.loads(response.read(3500000))
        if isinstance(history,dict) and str(history.get("op","")).startswith("term_"):return result
        if history in ("operations","ops_log") or isinstance(history,dict) and history.get("op")=="save_ops":
            return result
        if history=="course_files":
            return result["items"]
        if isinstance(history,dict) and history.get("op")=="save_files":
            return result
        if history == "directory":
            return result["labels"]
        if history == "list":
            return result["items"]
        if history and result["rev"] != history:
            raise ValueError
        if verify and result["sessions"] != json.loads(Path(__file__).with_name("demo32.json").read_text()):
            raise ValueError
        raw = result["body"]
        if json.loads(raw)[:2] != ["TEST-SDH-1",SOURCE] or not result["rev"]:
            raise ValueError
        if body is not None and raw != body:
            raise ValueError
        return result["rev"], raw
    except HTTPError as e:
        if e.code == 409 or (e.code==404 and isinstance(history,dict)):
            raise Conflict from None
        raise SyncError("TEST · Supabase HTTP " + str(e.code)) from None
    except Exception:
        raise SyncError("TEST · Chưa xác minh được dữ liệu Supabase.") from None


def transact(source, expected=None, body=None):
    if source == SOURCE and use_bridge():
        return signed_calendar(expected, body, verify=body is None)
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


def viewing(ss):
    return ss.get("route", "Tổng quan") in ("Tổng quan", "Lịch giảng")


@st.fragment(run_every=30)
def watch_calendar(source, displayed, started):
    from time import monotonic

    if monotonic() - started < 2:
        return
    try:
        latest, _ = transact(source)
    except OSError:
        st.warning("Chưa kiểm tra được lịch chung. Sẽ thử lại sau 30 giây.")
        return
    if latest != displayed:
        st.rerun()


def audit_rows(base, before, after):
    from changes import identity, apply_history, describe
    def flatten(raw):
        state = versions.decode(raw, base)
        result = {}
        for r in apply_history(base, state["changes"]):
            key = (r.schedule_id, f"Bài {r.stt} · Tổ {r.group_label}")
            result[key] = describe(r)
        for code, num, group in state["locks"]:
            result[code, f"Khóa bài {num} · Tổ {group}"] = "Khóa"
        for teacher, day, shift in state["busy"]:
            result[teacher, f"{day:%d/%m/%Y} · {shift}"] = "Bận"
        for code, (a,b,d) in state["policy"]["courses"].items():
            result[code, "Quy tắc học phần"] = f"{a} · {b} · {d or '—'}"
        for (a,b), (minutes,level) in state["policy"]["routes"].items():
            result[a+" → "+b, "Di chuyển"] = f"{minutes} phút · {level}"
        return result
    left, right = flatten(before), flatten(after)
    return [{"Đối tượng":k[0], "Nội dung":k[1], "Trước":left.get(k,"—"),
             "Sau":right.get(k,"—")} for k in sorted(left.keys() | right.keys())
            if left.get(k) != right.get(k)]


def audit_panel(base):
    if st.session_state.get("role") != "Giáo vụ":
        return
    st.subheader("Nhật ký lưu lịch chung")
    st.caption("100 lần lưu gần nhất · Giờ Việt Nam · Tên tự khai chưa được xác minh.")
    try:
        items = signed_calendar(history="list")
        kinds = {"staff":"Tài khoản cá nhân","declared":"Tự khai"}
        labels = {i["rev"]:i["stamp"]+" · "+(i.get("actor") or "Chưa rõ người lưu")+
                  " · "+i["rev"][:8] for i in items}
        if not items:
            st.info("Chưa có bản lưu.")
            return
        rev = st.selectbox("Chọn lần lưu để đối chiếu",list(labels),format_func=labels.get)
        item = next(i for i in items if i["rev"] == rev)
        st.text(kinds.get(item.get("identity_kind"),"Không có định danh")+
                " · Phiên "+(item.get("session_ref") or "—"))
        prior = item.get("previous_rev")
        if prior:
            before = signed_calendar(history=prior)[1]
            after = signed_calendar(history=rev)[1]
            diff = audit_rows(base, before, after)
            st.caption(f"{prior[:8]} → {rev[:8]} · {len(diff)} mục thay đổi")
            if diff:
                st.dataframe(diff,hide_index=True,width="stretch")
            else:
                st.info("Không có khác biệt về lịch, khóa buổi, lịch bận hoặc quy tắc.")
        else:
            st.info("Mốc ban đầu. Chưa có bản trước để đối chiếu.")
    except (OSError, KeyError, ValueError, TypeError, IndexError, OverflowError, RecursionError):
        st.warning("Chưa đọc được nhật ký Supabase. Lịch đang dùng được giữ nguyên.")


def archive_panel(base, rev):
    ss = st.session_state
    if ss.get("role") != "Giáo vụ":
        return
    st.subheader("Lịch sử trên Supabase")
    st.caption("Tự lưu mỗi lần ghi lịch chung · 100 bản gần nhất · Giờ Việt Nam")
    try:
        items = signed_calendar(history="list")
        labels = {i["rev"]: i["stamp"] + " · " + i["rev"][:8] +
                  (" · Đang dùng" if i["rev"] == rev else "") for i in items}
        if not labels:
            st.info("Chưa có bản lưu trên Supabase.")
            return
        selected = st.selectbox("Bản lưu chung", list(labels), format_func=labels.get)
        if st.button("Xem trước bản trên Supabase"):
            _, snapshot = signed_calendar(history=selected)
            versions.decode(snapshot, base)
            ss.restore_input = snapshot
            ss.archive_selection = selected
        if ss.get("archive_selection") and ss.get("restore_input"):
            st.caption("Đã yêu cầu xem bản " + ss.archive_selection[:8] +
                       ". Đối chiếu bên dưới. Khôi phục chỉ thay lịch trên máy này. "
                       "Chọn Lưu lên lịch chung để tạo phiên bản mới cho mọi thiết bị.")
    except (OSError, KeyError, TypeError, ValueError, IndexError, OverflowError, RecursionError):
        st.warning("Chưa đọc được lịch sử Supabase. Lịch đang xem được giữ nguyên.")


def panel(base, admin):
    ss = st.session_state
    source = versions.stamp(base)
    try:
        remote = use_bridge()
        rev, raw = transact(source)
        auto = remote and source == SOURCE and raw is not None
        if auto and (not admin or viewing(ss)):
            from time import monotonic
            watch_calendar(source, rev, monotonic())
        if admin:
            st.sidebar.caption("Supabase · Lịch chung" if remote else "SQLite · Lưu tạm")
            if remote and source != SOURCE:
                with st.popover("Xem Host kết nối"):
                    show_host()
        if not admin or "shared_rev" not in ss or (ss.get("shared_rev") is None and raw is not None and versions.current(base, ss) == raw):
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
        if auto and ss.shared_rev == rev and current == raw:
            ss["_synced_body"] = raw
            ss["_synced_rev"] = rev
        if (auto and ss.shared_rev != rev and viewing(ss)
                and not ss.get("calendar_draft") and not ss.get("preview_latest")
                and ss.shared_rev and ss.shared_rev == ss.get("_synced_rev")
                and current == ss.get("_synced_body")):
            state = versions.decode(raw, base)
            ss.update(state)
            ss.shared_rev = rev
            ss["_synced_body"] = raw
            ss["_synced_rev"] = rev
            current = raw
            st.success("Đã nhận lịch mới từ thiết bị khác.")
        stale = ss.shared_rev != rev
        dirty = current != (raw or original)
        draft = bool(ss.get("calendar_draft"))
        clean = auto and not stale and not dirty and not draft
        ss["_legacy_ready"]=clean
        from hashlib import sha256
        local=(ss.shared_rev or "chưa lưu")[:8]
        status="Bản nháp chưa duyệt" if draft else "Có thay đổi chưa lưu chung" if dirty and not stale else "Đang dùng bản cũ" if stale else "Đã khớp lịch chung"
        with st.container(border=True):
            st.subheader(f'#{ss.get("term_rev",0)} · Lịch gốc 2027')
            st.write(f"{status} · Bản đang sửa {local} · Bản chung {rev[:8] or 'chưa lưu'}")
            if dirty or stale:
                st.caption("Mã nội dung trong phiên · "+sha256(current.encode()).hexdigest()[:8])
            if stale:st.warning("Bản đang sửa khác phiên bản mới nhất. Đã khóa lưu chung để tránh ghi đè.")
            if ss.get("_excel_preview") and ss.get("route")!="Thay lịch & khôi phục":
                st.warning("Excel đang xem trước chưa áp dụng. Mọi chỉnh sửa tại đây thuộc lịch gốc.")
                st.text(ss._excel_preview[0])
                def reopen():
                    ss.route="Thay lịch & khôi phục"
                    ss.full_term_view=False
                st.button("Quay lại bản Excel",on_click=reopen)
        label = "Đã khớp lịch chung · "+rev[:8]+(" · 30 giây" if viewing(ss) else "")
        with (st.expander(label) if clean else st.container(border=True)):
            st.markdown("**Phiên bản trong kho chung · " + (rev[:8] or "Lịch gốc") + "**")
            if remote:
                if viewing(ss):
                    st.caption("Tự kiểm tra mỗi 30 giây. Lịch mới chỉ được nhận khi không có thay đổi dở.")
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
            needs_name = auto and dirty and not stale and not draft
            personal = ss.get("staff_id")
            name = personal
            if needs_name and not personal:
                name = st.text_input("Tên hoặc mã người lưu (tự khai)",value=ss.get("last_actor",""),
                                     max_chars=60, help="Chỉ nhập tên hoặc mã giáo vụ, không nhập mật khẩu.").strip()
            if needs_name and personal:
                st.text("Người lưu · " + personal)
            check, publish = st.columns(2)
            if check.button("Kiểm tra cập nhật"):
                st.rerun()
            if publish.button("Lưu lên lịch chung", disabled=stale or draft or not dirty or (needs_name and not name), type="primary"):
                if len(current.encode()) > versions.MAX:
                    st.error("Bản lịch quá lớn. Hãy xuất Excel.")
                    return ss.changes
                versions.decode(current, base)
                if auto:
                    ss.last_actor = name
                    ss.audit_actor = dict(name=name, kind="staff" if personal else "declared",
                                          session=ss.setdefault("audit_session",uuid4().hex[:12]))
                ss.shared_rev, _ = transact(source, ss.shared_rev, current)
                st.rerun()
            if stale:
                st.download_button("Tải lịch máy này trước khi nhận", current.encode(),
                                   "lich_may_TEST.json", "application/json", on_click="ignore")
                agree = st.checkbox("Thay lịch và đặt lại phiên TEST, kể cả công việc tạm", key="replace_"+rev)
                if st.button("Nhận lịch chung", disabled=draft or not agree, key="receive_"+rev):
                    if raw is not None:
                        versions.decode(raw, base)
                    keep = {k:ss[k] for k in ("role","staff_id","audit_session","last_actor") if k in ss}
                    ss.clear()
                    ss.update(keep)
                    st.rerun()
        if auto and ss.get("route") == "Phiên bản lịch":
            archive_panel(base, rev)
        if auto and ss.get("route") == "Nhật ký & khôi phục":
            audit_panel(base)
        return ss.changes
    except Conflict:
        st.warning("Thiết bị khác vừa lưu. Thay đổi của anh vẫn còn trong phiên.")
    except (sqlite3.Error, OSError, ValueError, TypeError, KeyError, IndexError, OverflowError, RecursionError) as error:
        st.error("Chưa đồng bộ lịch chung.")
        if admin:
            st.caption(str(error) if isinstance(error, SyncError) else "DB10 · Không đọc được kho hoặc dữ liệu lịch TEST.")
            if source != SOURCE:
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
