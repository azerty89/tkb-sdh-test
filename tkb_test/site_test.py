"""Isolated Streamlit entry point. No import of the production UI."""
from pathlib import Path
import sys
import copy
import hmac
import os
from datetime import datetime, timedelta
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent))
import mail_sim as mail
from synthetic import schedule

st.set_page_config(page_title="TEST · Giáo vụ SĐH",page_icon="🧪",layout="wide")
st.markdown("""<style>
.block-container{max-width:1200px;padding-top:3.6rem}
.testflag{background:#103750;color:#fff;border-radius:12px;padding:15px 20px;
font-size:15px;letter-spacing:.3px;border-left:7px solid #efb44f}
[data-testid="stMetric"]{padding:12px 16px;background:#edf6f6;color:#113e4b;border-radius:12px}
</style><div class="testflag"><b>TEST · DỮ LIỆU THỬ NGHIỆM</b>　/　Không gửi thư thật · Không ghi vào hệ thống chính</div>""",unsafe_allow_html=True)
ss=st.session_state


def password(key):
    try:
        return st.secrets.get(key) or os.getenv(key)
    except FileNotFoundError:
        return os.getenv(key)


roles={"Giáo vụ":"TEST_ADMIN_PASSWORD","Chỉ xem lịch":"TEST_VIEWER_PASSWORD"}
keys={role:password(key) for role,key in roles.items()}
if not all(isinstance(v,str) and len(v)>=12 for v in keys.values()) or len(set(keys.values()))!=2:
    st.error("TEST đang khóa. Cần hai mật khẩu TEST riêng biệt, tối thiểu 12 ký tự.")
    st.stop()
if "role" not in ss:
    st.title("Giáo vụ sau đại học")
    st.caption("Môi trường thực hành • Dữ liệu giả")
    with st.form("login", clear_on_submit=True):
        role=st.selectbox("Vai trò",list(roles))
        value=st.text_input("Mật khẩu TEST",type="password")
        if st.form_submit_button("Đăng nhập",type="primary"):
            if hmac.compare_digest(value.encode(),keys[role].encode()):
                ss.role=role
                st.rerun()
            else:
                st.error("Mật khẩu TEST chưa đúng.")
    st.stop()


@st.cache_data
def timetable():
    return schedule()


rows,notes,conflicts=timetable()
admin=ss.role=="Giáo vụ"
with st.sidebar:
    st.header("TKB · SĐH")
    st.caption("HỌC KỲ MÔ PHỎNG · 2027")
    pages=["Lịch giảng"]
    if admin:
        pages=["Email & nhắc việc",*pages,"Kiểm tra giao ca","Xem mẫu GĐ2","Nhật ký & khôi phục"]
    page=st.radio("Điều hướng",pages)
    st.divider()
    st.caption(ss.role+" · Dữ liệu chỉ tồn tại trong phiên này.")
    if st.button("Đăng xuất"):
        ss.clear()
        st.rerun()
if page=="Lịch giảng":
    st.title(page)
    a,b,c=st.columns(3)
    a.metric("Mã lịch",len({r.schedule_id for r in rows}))
    b.metric("Dòng lịch theo tổ",len(rows))
    c.metric("Trùng GV hoặc phòng",len(conflicts))
    lecturer=st.selectbox("Giảng viên",["Tất cả"]+sorted({r.lecturer for r in rows}))
    st.dataframe([{"Ngày":r.session_date,"Ca":r.shift,"Mã lịch":r.schedule_id,"Bài":r.stt,
                   "Tổ":r.group_label,"Giảng viên":r.lecturer,"Phòng":r.room}
                  for r in sorted(rows,key=lambda x:x.session_date)
                  if lecturer=="Tất cả" or r.lecturer==lecturer],hide_index=True,width="stretch")
    for msg in notes:
        st.warning(msg)
    st.stop()
if not admin:
    st.stop()
if page=="Xem mẫu GĐ2":
    st.caption("Mẫu tương tác độc lập · Thay đổi sẽ mất khi tải lại.")
    st.iframe((Path(__file__).resolve().parents[1]/"preview.html").read_text(encoding="utf-8"),
                    height=1000)
    st.stop()
if page=="Kiểm tra giao ca":
    st.title(page)
    st.write("Thử thêm một buổi vào ngày đã có lịch Chiều. Chỉ kiểm tra phòng và giảng viên của buổi đã chọn.")
    choices=[r for r in rows if r.shift=="Chiều"]
    r=st.selectbox("Buổi đã xếp",choices,format_func=lambda x:
        f"{x.session_date:%d/%m} · {x.schedule_id} · Tổ {x.group_label} · {x.lecturer} · {x.room}")
    start=st.slider("Giờ bắt đầu buổi mới (phút sau 16:00)",0,60,30)
    teacher=st.checkbox("Cùng giảng viên",True)
    room=st.checkbox("Cùng phòng",True)
    minutes=max(0,50-start)
    st.write(f"Ca Chiều kết thúc 16:50 · Buổi mới bắt đầu {16+start//60}:{start%60:02d} · Giao {minutes} phút")
    if minutes and (teacher or room):
        st.error("Trùng " + " và ".join(x for x,on in [("giảng viên",teacher),("phòng",room)] if on)
                 + ". Thử bắt đầu từ 16:50.")
        if minutes<30:
            st.warning("Ngưỡng cũ 30 phút bỏ sót trường hợp này.")
    else:
        st.success("Không trùng phòng hoặc giảng viên với buổi đã chọn.")
    st.stop()
if "sim" not in ss:
    ss.sim=mail.init()
    ss.clock=datetime(2027,3,15,8,30)
state=ss.sim
tasks=state["tasks"]
labels={"pending":"Chờ duyệt","sent":"Chờ phản hồi","received":"Đã nhận, chờ kiểm tra",
        "revision":"Cần bổ sung","bounced":"Lỗi địa chỉ","approved":"Hoàn thành","done":"Hoàn thành"}
st.title(page)
st.caption("Đồng hồ mô phỏng · "+ss.clock.strftime("%d/%m/%Y %H:%M")+" · Giờ Việt Nam")
if page=="Nhật ký & khôi phục":
    st.info("Bản sao nằm trong phiên TEST hiện tại. Đăng xuất sẽ xóa cả bản sao.")
    left,right=st.columns(2)
    if left.button("Tạo bản sao"):
        ss.backup=copy.deepcopy((state,ss.clock))
        st.success("Đã lưu mốc khôi phục.")
    if right.button("Khôi phục bản sao",disabled="backup" not in ss):
        ss.sim,ss.clock=copy.deepcopy(ss.backup)
        st.rerun()
    if state["events"]:
        st.dataframe(list(reversed(state["events"])),hide_index=True,width="stretch")
    else:
        st.info("Chưa có sự kiện. Hãy duyệt một nhiệm vụ thử.")
    st.stop()
a,b,c=st.columns(3)
a.metric("Nhiệm vụ",len(tasks))
b.metric("Chờ phản hồi",sum(t["status"]=="sent" for t in tasks.values()))
c.metric("Lượt nhắc",sum(t.get("reminders",0) for t in tasks.values()))
st.subheader("Thử một chuỗi nhắc việc")
st.caption("Duyệt một thư, chuyển ngày rồi giả lập thư trả lời. Sau khi nhận đủ, chuyển ngày để kiểm tra hệ thống dừng nhắc.")
code=st.selectbox("Mã nhiệm vụ",list(tasks))
t=tasks[code]
with st.container(border=True):
    st.markdown("**"+t["title"]+"**")
    st.write(t["recipient"]," · Hạn ",t["due"]," · ",labels.get(t["status"],t["status"]))
    col1,col2,col3=st.columns(3)
    if col1.button("Duyệt gửi mô phỏng",disabled=t["status"]!="pending",type="primary"):
        mail.approve(state,code,ss.clock)
        st.rerun()
    if col2.button("Chạy kiểm tra"):
        mail.tick(state,ss.clock)
        st.rerun()
    if col3.button("Sang ngày tiếp theo"):
        ss.clock+=timedelta(days=1)
        mail.tick(state,ss.clock)
        st.rerun()
    kinds={"Đủ tài liệu":"complete","Thiếu tài liệu":"incomplete","Thư tự động":"auto","Báo lỗi địa chỉ":"bounce"}
    kind=st.selectbox("Phản hồi giả lập",list(kinds))
    if st.button("Ghi nhận phản hồi",disabled=t["status"] not in ("sent","revision")):
        mail.reply(state,code,kinds[kind],ss.clock)
        st.rerun()
st.subheader("Theo dõi nhiệm vụ")
st.dataframe([{"Mã":k,"Nhiệm vụ":v["title"],"Hạn":v["due"],"Trạng thái":labels.get(v["status"],v["status"]),
               "Lần nhắc":v.get("reminders",0)} for k,v in tasks.items()],hide_index=True,width="stretch")

with st.expander("Power Automate · Trao đổi JSON thử nghiệm"):
    import bridge
    import secrets
    if "run_id" not in ss:
        ss.run_id=secrets.token_hex(12)
    st.caption("Chỉ dùng dữ liệu giả. Xuất mã và trạng thái, không xuất người nhận. Dán kết quả mô phỏng trong cùng phiên.")
    st.download_button("Tải nhiệm vụ TEST",bridge.export(state,ss.run_id),
                       "TKB_TEST.json","application/json")
    st.code('{"mode":"TEST","run":"'+ss.run_id+'","responses":[{"code":"'+code+'","kind":"complete","id":"demo01"}]}',language="json")
    raw=st.text_area("Kết quả JSON thử nghiệm",max_chars=32768)
    if st.button("Đối chiếu phản hồi TEST"):
        try:
            new,count=bridge.apply(state,ss.run_id,raw,ss.clock)
        except (ValueError,RecursionError):
            st.error("Kiểm tra phiên, mã việc đã duyệt và cấu trúc phản hồi TEST. Không ghi thay đổi.")
        else:
            if count:
                ss.sim=new
                st.rerun()
            else:
                st.info("Các mã phản hồi này đã được ghi nhận.")
