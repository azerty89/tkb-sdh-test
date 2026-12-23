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

st.set_page_config(page_title="TEST · Giáo vụ SĐH · Phiên bản",page_icon="🧪",layout="wide")
import dashboard as ui
import office_test_ui as office
import academic_test as academic
import assistant_test as helper
import terms
import changes
ui.start()
ss=st.session_state


def password(key):
    try:
        return st.secrets.get(key) or os.getenv(key)
    except FileNotFoundError:
        return os.getenv(key)



@st.cache_resource(ttl=45, show_spinner=False)
def check_test_storage():
    import shared_schedule as shared
    if not shared.use_bridge():
        return None
    try:
        head=terms.call("term_head")
        if head["origin"]:
            active=terms.decode(head["records"])
            return f"Supabase · Phiên bản {head['origin']} · {len({r.schedule_id for r in active})} mã lịch · {len(active)} buổi"
        rev, raw = shared.signed_calendar(verify=True)
        import versions
        base = schedule()[0]
        versions.decode(raw, base)
        status = "Supabase · Đã đối chiếu 32 lịch · 540 buổi · " + rev[:8]
        try:
            directory = shared.signed_calendar(history="directory")
            named = versions.named_rows(base,directory)
            state=versions.decode(raw,named)
            from synthetic import live_conflicts
            current=changes.apply_history(named,state["changes"])
            live_conflicts(current)
            if len({r.schedule_id for r in current}) != 32:
                return status + " · Thiếu mã lịch"
            if len(named)!=540 or not all(r.lecturer and r.room and r.subject and r.cohort for r in named):
                return status + " · Danh mục thiếu dữ liệu"
            try:
                files=office.read(current)
            except Exception:
                return status + " · Đã ghép tên 540/540 · Chưa đọc được hồ sơ"
            try:
                ops=academic.load()
                helper.rehearse(helper.pack(raw,files,ops),named)
                if sum(x["Buổi theo tổ"] for x in academic.workload(current))!=len(current):
                    raise ValueError
                if not hasattr(office,"queue"):
                    raise ValueError
                assert len(academic.progress(current,files,{k:k for k in files},ops["items"],datetime(2027,3,15).date()))==32
                return status + f" · Đã ghép tên 540/540 · {len(files)} hồ sơ · Đã đọc lại bản sao TEST"
            except Exception:
                return status + " · Đã ghép tên 540/540 · Chưa xác minh được điều hành"
        except Exception as exc:
            return status + " · Lỗi danh mục " + type(exc).__name__
    except Exception as e:
        try:
            code = str(e) if isinstance(e, shared.SyncError) else "TEST"
            return code + " · Chờ kết nối"
        except Exception:
            return "TEST · Chưa khởi tạo được khóa máy chủ"


@st.cache_resource(show_spinner=False, max_entries=5)
def check_continuous_teaching(order,next_day):
    # Fixed synthetic case only. No session role, storage or external services.
    from datetime import date
    from synthetic import Row
    import trip_solver as ts
    rows=[Row("QA",date(2027,1,4+i),"Sáng",i+1,"Chung",name,"P","QA","L",3,"LT")
          for i,name in enumerate("ABAB")]
    course=dict(start="2027-01-04",end="2027-01-07",strict=True,weekday="SANG",
                sat="",location="X",flex=[1,2,3,4])
    plan=dict(courses={"QA":course},blocked=[])
    cfg=dict(home="H",cap=2,wait=0,span=5,minutes=480,routes={},sub=False,
             continuous=True,fare=0,perday=0)
    if order:
        if order not in (("A","B"),("B","A")):
            raise ValueError("QA")
        cfg.update(teacher_order=order,order_codes=["QA"],next_day=next_day)
    result=next(iter(ts.solve(rows,plan,cfg,set()).values())) if order else ts.solve(rows,plan,cfg,set())["Dạy liên tục · CP-SAT"]
    if order and [x.lecturer for x in ts.ordered(result)]!=[name for name in order for _ in range(2)]:
        raise ValueError("QA")
    sequence=" → ".join(x.lecturer for x in ts.ordered(result))
    if ts.validate(result,plan,cfg,rows,set()) or any(ts.continuity(result,plan).values()):
        raise ValueError("QA")
    return sequence


roles={"Giáo vụ":"TEST_ADMIN_PASSWORD","Chỉ xem lịch":"TEST_VIEWER_PASSWORD"}
keys={role:password(key) for role,key in roles.items()}
if not all(isinstance(v,str) and len(v)>=12 for v in keys.values()) or len(set(keys.values()))!=2:
    st.error("TEST đang khóa. Cần hai mật khẩu TEST riêng biệt, tối thiểu 12 ký tự.")
    st.stop()
accounts=office.accounts(password("TEST_STAFF"),password("TEST_LECTURERS"),keys.values())
if ss.get("staff_id") and not any(r==ss.get("role") and n==ss.staff_id for r,n,_ in accounts):
    ss.clear()
if "role" not in ss:
    st.title("Giáo vụ sau đại học")
    st.caption("TEST · GĐ17.2 · Chọn thứ tự giảng viên đi dạy · Không gửi email thật")
    with st.form("login", clear_on_submit=True):
        role=st.selectbox("Vai trò",list(roles)+["Giảng viên"])
        value=st.text_input("Mật khẩu TEST",type="password")
        if st.form_submit_button("Đăng nhập",type="primary"):
            person=office.identify(role,value,accounts)
            if person:
                ss.staff_id=person
                ss.role=role
                st.rerun()
            elif role in keys and hmac.compare_digest(value.encode(),keys[role].encode()):
                ss.role=role
                st.rerun()
            else:
                st.error("Mật khẩu TEST chưa đúng.")
    with st.expander("Thử xếp liên tục trên 4 buổi mẫu"):
        st.caption("Dữ liệu giả · Không lưu vào lịch chung")
        from travel_ui import teacher_controls
        sample_order,_,sample_next=teacher_controls(["A","B"],False,"qa_only")
        if st.button("Xếp thử A → B → A → B"):
            try:
                st.success(f"{check_continuous_teaching(tuple(sample_order),sample_next)} · 4 buổi · 0 lượt quay lại")
            except Exception:
                st.warning("Chưa xác minh được bộ xếp lịch. Lịch chung vẫn giữ nguyên.")
    status = check_test_storage()
    if status is not None:
        st.caption(status)
        # Process start time survives Streamlit reruns and cache invalidation.
        try:
            from datetime import timezone
            try:
                import psutil
                started = psutil.Process().create_time()
            except ImportError:
                ticks = Path("/proc/self/stat").read_text().rsplit(")", 1)[1].split()[19]
                boot = next(line.split()[1] for line in Path("/proc/stat").read_text().splitlines()
                            if line.startswith("btime "))
                started = int(boot) + int(ticks) / os.sysconf("SC_CLK_TCK")
            vn = datetime.fromtimestamp(started, timezone(timedelta(hours=7)))
            st.caption(vn.strftime("Máy chủ TEST khởi động lúc %H:%M:%S · %d/%m/%Y (VN)"))
        except (OSError, ValueError, StopIteration, IndexError, RuntimeError, AttributeError):
            pass
    st.stop()


import shared_schedule
try:
    term_head=terms.route()
except (shared_schedule.Conflict,OSError,KeyError,ValueError,TypeError):
    st.error("Chưa xác nhận được phiên bản lịch. Tải lại để kiểm tra trước khi lưu.")
    if st.button("Tải lại phiên bản"):st.rerun()
    st.stop()

# Read the small fixture directly. Cached rows from previous releases had fewer fields.
rows,notes,conflicts=schedule()

admin=ss.role=="Giáo vụ"
import shared_schedule
if shared_schedule.use_bridge():
    import versions
    try:
        if "display_directory" not in ss:
            try:
                ss.display_directory=shared_schedule.signed_calendar(history="directory")
            except shared_schedule.SyncError:
                ss.display_directory=shared_schedule.signed_calendar(history="directory")
        rows=versions.named_rows(rows,ss.display_directory)
    except (OSError,KeyError,ValueError,TypeError,AttributeError) as exc:
        st.error("Chưa tải được danh mục tên. Lịch không bị thay đổi.")
        st.caption("Lỗi danh mục · " + type(exc).__name__)
        if st.button("Đăng xuất"):
            ss.clear()
            st.rerun()
        if st.button("Tải lại danh mục"):
            ss.pop("display_directory",None)
            st.rerun()
        st.stop()
    if ss.role!="Giảng viên":
        with st.sidebar.expander("Ghi chú về tên và địa điểm"):
            st.write("Hai vị trí giảng dạy tại bệnh viện chỉ có tên đơn vị. Ký hiệu TT và BV HN được giữ theo bảng phân công.")
            st.write("Các buổi dưới đây dùng phòng TT lớn theo bảng phân công. Bài 8 chia hai phòng theo thứ tự tổ trong lịch dựng lại, tổ 1 phòng lớn và tổ 2 phòng nhỏ.")
            for code,n,g in ss.display_directory["ambiguous"]:
                st.text(f"{code} · {ss.display_directory['courses'][code][0]} · Bài {n} · Tổ {g}")
if admin:
    import versions
    base=rows
    roster=sorted({r.lecturer for r in rows if r.lecturer})
    import availability
    ss.setdefault("policy",{"courses":{},"routes":{}})
    ss.setdefault("busy",set())
    ss.setdefault("locks",set())
    ss.setdefault("batch_sizes",{})
    ss.setdefault("changes",[])
import shared_schedule
ss["_legacy_ready"]=False
history=shared_schedule.panel(rows,admin)
if history:
    rows=changes.apply_history(rows,history)
if ss.role=="Giảng viên":
    teacher=ss.get("display_directory",{}).get("staff",{}).get(ss.staff_id,ss.staff_id)
    office.teacher_view(rows,teacher)
    st.stop()
with st.sidebar:
    ui.brand()
    st.caption("HỌC KỲ MÔ PHỎNG · 2027")
    pages=["Lịch giảng"]
    if admin:
        pages=["Tổng quan",*pages,terms.PAGE,*helper.PAGES,*academic.PAGES,"Phiên bản lịch","Danh mục & nhập Excel","Xếp lại lịch","Quy tắc xếp lịch","Phân công giảng dạy","Điều chỉnh lịch","Báo cáo & xuất lịch","Giảng viên & quyền","Hồ sơ học phần","Hàng đợi nhắc việc","Công việc","Email & nhắc việc","Kiểm tra giao ca","Xem mẫu GĐ2","Nhật ký & khôi phục"]
    if admin and ss.pop("preview_latest",False):
        ss.route="Phiên bản lịch"
    page=st.radio("Điều hướng",pages,key="route")
    st.divider()
    st.caption(ss.role)
    if ss.get("staff_id"):
        st.text(ss.staff_id)
    if admin:
        versions.autosave(base)
    if st.button("Đăng xuất"):
        ss.clear()
        st.rerun()
if admin and ss.busy and page!="Xếp lại lịch":
    affected=sum(availability.busy_at(r,ss.busy) for r in rows)
    if affected:
        st.warning(f"Còn {affected} buổi trùng lịch bận. Vào Xếp lại lịch để xử lý trước khi dùng báo cáo.")
if page in ("Tổng quan","Lịch giảng"):
    if admin:
        if page=="Tổng quan" and "save_token" not in ss:
            resume=st.components.v2.component("sdh_resume",html="<div></div>",js="""
export default function({parentElement,data,setTriggerValue}) {
 const root=parentElement.querySelector('div');
 root.replaceChildren();
 try {
   const latest=JSON.parse(localStorage.getItem('sdh-test-v1-versions')||'[]')[0];
   if(!latest || typeof latest.body!=='string' || latest.body===data.current ||
      latest.body.length>data.limit) return;
   const button=document.createElement('button');
   button.type='button';
   button.style.cssText='width:100%;padding:14px;background:#e8f5f3;color:#0d4653;border:1px solid #a6d2ca;border-radius:10px;font:600 15px/1.5 sans-serif;cursor:pointer';
   button.textContent='Xem trước bản gần nhất trên máy này · '+String(latest.when||'').slice(0,32);
   button.onclick=()=>setTriggerValue('pick',latest.body);
   root.appendChild(button);
 } catch { return; }
}
""")
            result=resume(data={"current":ss.save_baseline,"limit":versions.MAX},
                          key="latest_preview",on_pick_change=lambda:None)
            if isinstance(result.pick,str) and result.pick:
                ss.restore_input=result.pick
                ss.preview_latest=True
                st.rerun()
        def navigate(target):
            ss.route=target
            ss.full_term_view=False
        with st.container(horizontal=True, gap="small"):
            target="Lịch giảng" if page=="Tổng quan" else "Tổng quan"
            st.button(target,on_click=navigate,args=(target,),type="primary")
            st.button("Xem bản nháp" if "calendar_draft" in ss else "Đổi ngày hoặc ca",
                      on_click=navigate,args=("Điều chỉnh lịch",))
            with st.popover("Thêm"):
                for target in pages[2:]:
                    if target!="Điều chỉnh lịch":
                        st.button(target,on_click=navigate,args=(target,),width="stretch")
        if ss.changes:
            st.caption(f"{len(ss.changes)} thay đổi lịch trong phiên TEST")
    if st.toggle("Toàn bộ 32 lịch · Xem cả kỳ",key="full_term_view"):
        ui.full_term(rows)
        st.stop()
if page=="Lịch giảng":
    st.title(page)
    st.caption("32 lịch · Ngày học mô phỏng · Chỉ sử dụng nội bộ.")
    a,b,c=st.columns(3)
    a.metric("Mã lịch",len({r.schedule_id for r in rows}))
    b.metric("Dòng lịch theo tổ",len(rows))
    from synthetic import live_conflicts
    conflicts=live_conflicts(rows)
    c.metric("Trùng GV hoặc phòng",len(conflicts))
    if conflicts:
        with st.expander("Xem các buổi trùng lịch"):
            st.dataframe([{"Ngày":x.session_date,"Ca":x.shift+" / "+y.shift,
                "Trùng":getattr(x,k),"Buổi thứ nhất":f"{x.subject} · Bài {x.stt} · Tổ {x.group_label}",
                "Buổi thứ hai":f"{y.subject} · Bài {y.stt} · Tổ {y.group_label}"} for x,y,k in conflicts],
                hide_index=True,width="stretch")
    ui.calendar_view(rows,ss.clock.date() if admin and "clock" in ss else datetime(2027,3,15).date())
    for msg in notes:
        st.warning(msg)
    st.stop()
if not admin:
    st.stop()
if page==terms.PAGE:
    try:terms.manage(term_head,rows)
    except (shared_schedule.Conflict,OSError):
        st.warning("Chưa xác minh được phiên bản. Tải lại để kiểm tra trước khi thử lại.")
    st.stop()
if page=="Phiên bản lịch":
    versions.show(base,rows)
    st.stop()
if page=="Danh mục & nhập Excel":
    import catalog
    catalog.show(rows,roster)
    st.stop()
if page=="Quy tắc xếp lịch":
    import rules
    rules.show(rows)
    st.stop()
if page=="Xếp lại lịch":
    availability.show(rows,roster)
    st.stop()
if page=="Báo cáo & xuất lịch":
    import reports
    reports.show(rows)
    st.stop()
if page=="Phân công giảng dạy":
    changes.assign(rows,roster)
    st.stop()
if page=="Điều chỉnh lịch":
    changes.edit(rows)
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
course_labels={r.schedule_id:f"{r.subject} · {r.cohort}" for r in rows}
for task_id, task in tasks.items():
    if task_id in course_labels:
        task["title"]="Hồ sơ · "+course_labels[task_id]
labels={"pending":"Chờ duyệt","sent":"Chờ phản hồi","received":"Đã nhận, chờ kiểm tra",
        "revision":"Cần bổ sung","bounced":"Lỗi địa chỉ","approved":"Hoàn thành","done":"Hoàn thành"}
if admin and page in helper.PAGES:
    try:
        helper.render(page,rows,base,ss.clock.date())
    except (OSError,ValueError,KeyError,TypeError,AttributeError):
        st.error("Chưa xác minh được dữ liệu TEST. Không thay đổi lịch.")
    st.stop()
if admin and page in academic.PAGES:
    try:
        academic.render(page,rows,course_labels,ss.clock.date(),office.read(rows) if page==academic.PAGES[0] else {},base)
    except shared_schedule.Conflict:
        st.warning("Có cập nhật mới. Tải lại trước khi lưu.")
    except (OSError,ValueError,KeyError,TypeError):
        st.error("Không thể xác nhận dữ liệu giáo vụ. Hãy tải lại.")
    if st.button("Tải lại dữ liệu"):st.rerun()
    st.stop()
if page=="Giảng viên & quyền":
    office.directory(rows,base,accounts,not ss.get("staff_id"))
    st.stop()
if page in ("Hồ sơ học phần","Hàng đợi nhắc việc"):
    try:
        records=office.read(rows)
        view=office.files if page=="Hồ sơ học phần" else office.queue
        view(rows,course_labels,ss.clock.date(),records)
    except shared_schedule.Conflict:
        st.warning("Hồ sơ đã thay đổi trên thiết bị khác. Tải lại để đối chiếu trước khi sửa.")
    except (OSError,TypeError,ValueError,KeyError):
        st.error("Chưa xác minh được hồ sơ. Kiểm tra lại trước khi lưu tiếp.")
    if st.button("Tải lại hồ sơ"):
        st.rerun()
    st.stop()
st.title(page)
st.caption("Đồng hồ mô phỏng · "+ss.clock.strftime("%d/%m/%Y %H:%M")+" · Giờ Việt Nam")
ss.setdefault("jobs",[])
if page=="Tổng quan":
    ui.overview(rows,ss.clock.date(),tasks,ss.jobs)
    st.stop()
if page=="Công việc":
    ui.work(rows,ss.clock.date(),ss.jobs)
    st.stop()
if page=="Nhật ký & khôi phục":
    st.info("Bản sao email chỉ lưu trong phiên. Để khôi phục lịch, mở Phiên bản lịch.")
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
code=st.selectbox("Học phần cần nhắc",list(tasks),format_func=lambda k:course_labels.get(k,k)+" · "+k)
t=tasks[code]
with st.container(border=True):
    st.markdown("**"+t["title"]+"**")
    st.caption("Địa chỉ mô phỏng · Không gửi thư thật")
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
