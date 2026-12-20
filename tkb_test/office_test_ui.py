"""TEST: role-specific views, shared document metadata and offline reminders."""
from datetime import date, timedelta
import csv
import io
import hmac
import re
from collections.abc import Mapping
import streamlit as st
import shared_schedule as store

DOCS={"outline":"Đề cương","plan":"Kế hoạch giảng dạy","attendance":"Điểm danh",
      "exam":"Đề thi","grade":"Bảng điểm"}
STATUS={"missing":"Chưa nộp","received":"Đã nhận","revise":"Cần bổ sung","accepted":"Đã duyệt"}
PENDING={"missing","revise"}


def accounts(staff,teachers,blocked):
    # Reject every ambiguous password, including collisions across roles.
    pool=[]
    for config,role in [(staff,"Giáo vụ"),(teachers,"Giảng viên")]:
        if not isinstance(config,Mapping):
            continue
        for name,secret in config.items():
            if not isinstance(name,str) or not name.strip() or len(name)>60:
                continue
            if role=="Giảng viên" and not re.fullmatch(r"GV (0[1-9]|1[0-9])",name):
                continue
            if isinstance(secret,str) and len(secret)>=12 and secret not in blocked:
                pool.append((role,name,secret))
    return [(r,n,s) for r,n,s in pool if sum(s==x[2] for x in pool)==1]


def identify(role,value,accounts):
    return next((n for r,n,s in accounts if r==role and
                 hmac.compare_digest(s.encode(),value.encode())),None)


def teacher_view(rows,teacher):
    import dashboard
    mine=[r for r in rows if r.lecturer==teacher]
    st.title("Lịch của tôi")
    st.text(teacher)
    if st.button("Đăng xuất"):
        st.session_state.clear()
        st.rerun()
    if not mine:
        st.info("Chưa có phân công.")
        return
    st.caption(f"{len(mine)} buổi theo tổ · {sum(r.hours for r in mine):g} giờ · Chỉ xem")
    dashboard.calendar_view(mine,mine[0].session_date)


def directory(rows,base,accounts,owner):
    st.title("Giảng viên và phân quyền")
    st.caption("Giờ theo phân công trong lịch TEST. Không bao gồm thông tin liên hệ.")
    access={(r,n) for r,n,_ in accounts}
    names=sorted({r.lecturer for r in base})
    stats=[]
    for name in names:
        part=[r for r in rows if r.lecturer==name]
        key=getattr(base,"codes",{}).get(name,name)
        stats.append({"Giảng viên":name,"Số lịch":len({r.schedule_id for r in part}),
                      "Buổi theo tổ":len(part),"Giờ":sum(r.hours for r in part),
                      "Truy cập cá nhân":"Đã cấu hình" if ("Giảng viên",key) in access else "Chưa cấu hình"})
    st.dataframe(stats,hide_index=True,width="stretch")
    name=st.selectbox("Xem phân công",names)
    import dashboard
    dashboard.table([r for r in rows if r.lecturer==name])
    if owner:
        with st.expander("Quản lý quyền truy cập"):
            st.write("Giáo vụ được chỉnh lịch và hồ sơ. Giảng viên chỉ xem lịch cá nhân. Người xem được xem toàn bộ lịch.")
            st.write("Trong Streamlit Secrets, mỗi mục của TEST_STAFF dùng tên nhân viên. TEST_LECTURERS dùng mã dưới đây. Mỗi mật khẩu phải riêng biệt, từ 12 ký tự. Xóa mục để thu hồi quyền khi phiên kiểm tra lại.")
            st.dataframe([{"Tên":n,"Mã cấu hình":getattr(base,"codes",{}).get(n,n)} for n in names],hide_index=True)
            st.caption("Giáo vụ cá nhân đã cấu hình: "+str(sum(r=="Giáo vụ" for r,n in access)))


def defaults(part):
    start=min(r.session_date for r in part)
    end=max(r.session_date for r in part)
    days=[start-timedelta(days=14),start-timedelta(days=7),end,end-timedelta(days=7),end+timedelta(days=14)]
    return {k:dict(state="missing",due=d.isoformat()) for k,d in zip(DOCS,days)}


def read(rows):
    groups={}
    for r in rows:
        groups.setdefault(r.schedule_id,[]).append(r)
    if store.use_bridge():
        records=store.signed_calendar(history="course_files")
    else:
        records=st.session_state.setdefault("local_files",[dict(code=k,rev=0,items={}) for k in groups])
    result={}
    for record in records:
        code=record["code"]
        docs=record["items"] or defaults(groups[code])
        if set(docs)!=set(DOCS):
            raise ValueError
        for item in docs.values():
            date.fromisoformat(item["due"])
            if item["state"] not in STATUS:
                raise ValueError
        result[code]=dict(record,items=docs)
    if set(result)!=set(groups):
        raise ValueError
    return result


def save(code,rev,items,editor):
    if st.session_state.role!="Giáo vụ" or not editor.strip():
        raise ValueError
    if store.use_bridge():
        result=store.signed_calendar(history=dict(op="save_files",code=code,rev=rev,items=items,editor=editor))
        if result["rev"]!=rev+1:
            raise ValueError
    else:
        record=next(r for r in st.session_state.local_files if r["code"]==code)
        if record["rev"]!=rev:
            raise store.Conflict
        record.update(rev=rev+1,items=items,editor=editor,stamp="Phiên TEST")


def pending(items,today):
    return [k for k,x in items.items() if x["state"] in PENDING and date.fromisoformat(x["due"])<today]


def files(rows,labels,today,data):
    ss=st.session_state
    st.title("Hồ sơ học phần")
    st.caption("Theo dõi trạng thái, không tải tài liệu thật. Hạn mẫu tính từ buổi đầu và cuối, có thể chỉnh trước khi lưu.")
    if ss.pop("file_saved",False):
        st.success("Đã lưu hồ sơ.")
    summary=[]
    for code,rec in sorted(data.items()):
        docs=rec["items"]
        summary.append({"Học phần và lớp":labels[code],"Mã":code,
                        "Đã duyệt":sum(x["state"]=="accepted" for x in docs.values()),
                        "Quá hạn":len(pending(docs,today)),
                        **{label:STATUS[docs[k]["state"]] for k,label in DOCS.items()}})
    a,b,c=st.columns(3)
    a.metric("Hồ sơ",len(summary))
    b.metric("Đã duyệt đủ",sum(r["Đã duyệt"]==len(DOCS) for r in summary))
    c.metric("Tài liệu quá hạn",sum(r["Quá hạn"] for r in summary))
    st.dataframe(summary,hide_index=True,width="stretch",height=240)
    out=io.StringIO()
    writer=csv.DictWriter(out,fieldnames=list(summary[0]))
    writer.writeheader()
    writer.writerows(summary)
    st.download_button("Tải tổng hợp CSV",out.getvalue().encode("utf-8-sig"),"ho_so_TEST.csv","text/csv")
    code=st.selectbox("Hồ sơ cần xem",sorted(data),format_func=lambda k:labels[k]+" · "+k)
    rec=data[code]
    if rec["rev"]:
        st.caption(f"Lần lưu {rec['rev']} · {rec['stamp']} · {rec['editor']}")
    st.caption("Lưu trước khi chuyển học phần. Trạng thái Đã nhận hoặc Đã duyệt sẽ dừng nhắc tài liệu đó.")
    rev=rec["rev"]
    if ss.get("_shown_code")==code and ss.get("_shown_rev")!=rev and not ss.get("_own_save"):
        st.warning("Hồ sơ đã đổi ở phiên khác. Đã tải bản mới, hãy đối chiếu trước khi sửa lại.")
    ss.pop("_own_save",None)
    ss["_shown_code"],ss["_shown_rev"]=code,rev
    with st.form(f"docs_{code}_{rev}"):
        updated={}
        for key,label in DOCS.items():
            item=rec["items"][key]
            left,right=st.columns([3,2])
            status=left.selectbox(label,list(STATUS),index=list(STATUS).index(item["state"]),
                                  format_func=STATUS.get,key=f"{code}_{rev}_{key}")
            due=right.date_input("Hạn · "+label,date.fromisoformat(item["due"]),format="DD/MM/YYYY",
                                 key=f"due_{code}_{rev}_{key}")
            updated[key]=dict(state=status,due=due.isoformat() if due else "")
        who=ss.get("staff_id") or st.text_input("Tên người cập nhật (tự khai)",max_chars=55).strip()
        ok=st.form_submit_button("Lưu hồ sơ",type="primary")
    if ok:
        if not who or not all(x["due"] for x in updated.values()):
            st.warning("Nhập tên người cập nhật và đủ các hạn.")
        elif updated==rec["items"]:
            st.info("Chưa có thay đổi.")
        else:
            editor=who if ss.get("staff_id") else "Tự khai · "+who
            save(code,rev,updated,editor)
            ss.file_saved=True
            ss["_own_save"]=True
            st.rerun()


def reminders(rows,data,today):
    seen=set()
    for r in rows:
        days=(r.session_date-today).days
        k=(r.schedule_id,r.session_date,r.shift,r.lecturer,r.room)
        if days in (1,7) and k not in seen:
            seen.add(k)
            yield (r.schedule_id,r.lecturer,f"Nhắc trước {days} ngày · {r.shift} · {r.room}",r.session_date)
    for code,rec in data.items():
        for key,item in rec["items"].items():
            due=date.fromisoformat(item["due"])
            left=(due-today).days
            if item["state"] in PENDING and (left in (7,1,0) or left<0):
                yield(code,"Phụ trách học phần",DOCS[key]+(" · Quá hạn" if left<0 else " · Đến hạn" if not left else f" · Còn {left} ngày"),due)


def queue(rows,labels,today,data):
    ss=st.session_state
    st.title("Hàng đợi nhắc việc")
    st.caption("Chỉ mô phỏng trong phiên. Không đọc Outlook, không gửi thư. Nhắc lịch trước 7 và 1 ngày, nhắc hồ sơ thêm vào ngày đến hạn và khi quá hạn.")
    day=st.date_input("Ngày chạy thử",today,format="DD/MM/YYYY")
    if not day:
        return
    history=ss.setdefault("mock_outbox",{})
    jobs={(day,*job):job for job in reminders(rows,data,day)}
    available=[k for k in jobs if k not in history]
    st.write(f"{len(available)} chờ duyệt · {len(jobs)-len(available)} đã mô phỏng trong ngày")
    if available:
        selected=st.selectbox("Xem trước thư",available,format_func=lambda k:f"{labels[k[1]]} · {k[2]} · {k[3]}")
        code,person,kind,due=jobs[selected]
        preview=f"[TEST] {labels[code]}\nKính gửi {person},\n{kind} · {due:%d/%m/%Y}.\nTrân trọng, Giáo vụ sau đại học."
        st.text(preview)
        if st.button("Ghi nhận mô phỏng",type="primary"):
            history[selected]=preview
            st.rerun()
    if history:
        with st.expander("Nhật ký mô phỏng"):
            for key,body in reversed(list(history.items())):
                st.text(f"{key[0]:%d/%m/%Y} · {body}")
    st.info("Để thử phản hồi và thư bị trả lại, mở Email & nhắc việc. Phản hồi giả không tự duyệt hồ sơ.")
