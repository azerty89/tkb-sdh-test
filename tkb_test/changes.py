"""One-session edits to the anonymous TEST calendar only."""
from datetime import date
import streamlit as st
from synthetic import SHIFTS

FIRST,LAST=date(2027,3,8),date(2027,11,18)


def identity(row):
    return row.schedule_id,row.stt,row.group_label


def apply_history(rows,history):
    index={identity(r):r for r in rows}
    for before,after in history:
        if index.get(identity(before))!=before or identity(before)!=identity(after):
            raise ValueError("Phiên bản lịch đã thay đổi.")
        index[identity(before)]=after
    return sorted(index.values(),key=lambda r:(r.session_date,SHIFTS[r.shift],r.schedule_id,r.stt))


def describe(r):
    return f"{r.session_date:%d/%m/%Y} · {r.shift} · {r.room or 'Chưa có phòng'} · {r.lecturer}"


def checked(rows,old,new):
    return problems(rows,old,new,st.session_state.busy,st.session_state.locks,st.session_state.policy)


def problems(rows,old,new,blocks=(),locks=(),policy=None):
    from availability import busy_at
    if identity(old) in locks:
        return ["Buổi đã khóa. Mở khóa tại Xếp lại lịch trước khi thay đổi."]
    errors=[]
    if old not in rows or not new.lecturer or new not in (old._replace(session_date=new.session_date,shift=new.shift),old._replace(lecturer=new.lecturer)):
        return ["Buổi gốc đã thay đổi. Hãy chọn lại."]
    if not new.session_date or not FIRST<=new.session_date<=LAST or new.shift not in SHIFTS:
        return ["Chọn ngày và ca trong kỳ thử nghiệm."]
    if old==new:
        return ["Chưa thay đổi ngày hoặc ca."]
    if busy_at(new,blocks):
        errors.append(f"{new.lecturer} bận trong ca đã chọn.")
    start,end=SHIFTS[new.shift]
    for other in rows:
        if identity(other)==identity(old) or other.session_date!=new.session_date:
            continue
        a,b=SHIFTS[other.shift]
        minutes=min(end,b)-max(start,a)
        if minutes<=0:
            continue
        reasons=[]
        if new.lecturer and new.lecturer==other.lecturer:
            reasons.append(new.lecturer)
        if new.room and new.room==other.room:
            reasons.append(new.room)
        if new.cohort==other.cohort and (new.group_label==other.group_label or
                "Chung" in (new.group_label,other.group_label)):
            reasons.append(new.cohort+" (cùng tổ hoặc học chung)")
        if reasons:
            errors.append(f"Trùng {', '.join(reasons)} với {other.schedule_id}, bài {other.stt}, tổ {other.group_label}, ca {other.shift} · giao {minutes} phút.")
    if policy:
        from rules import check
        errors.extend(check(new,(r for r in rows if identity(r)!=identity(old)),policy)[0])
    return errors


def edit(rows,review_only=False):
    ss=st.session_state
    history=ss.changes
    if not review_only:
        st.title("Điều chỉnh lịch")
        st.caption("Duyệt thử chỉ sửa bản trong phiên. Để đồng bộ, chọn Lưu lên lịch chung ở đầu trang.")
    if "edit_notice" in ss:
        st.success(ss.pop("edit_notice"))
    draft=ss.get("calendar_draft")
    if draft:
        old,new=draft
        st.subheader("Đối chiếu bản nháp")
        st.write(f"{old.schedule_id} · {old.subject} · {old.cohort} · Bài {old.stt} · Tổ {old.group_label}")
        st.write("**Hiện tại**　"+describe(old))
        st.write("**Đề xuất**　"+describe(new))
        errors=checked(rows,old,new)
        for message in errors:
            st.error(message)
        if not errors:
            from rules import preview
            preview(rows,[draft],ss.policy)
        if old.lecturer!=new.lecturer:
            st.caption("Cần xác nhận chuyên môn trước khi phân công thật.")
        if st.button("Duyệt thử",type="primary",disabled=bool(errors)) and not checked(rows,old,new):
            history.append(draft)
            del ss.calendar_draft
            ss.edit_notice="Đã sửa trong phiên. Chọn Lưu lên lịch chung để đồng bộ · "+describe(new)
            ss.focus_day=new.session_date
            st.rerun()
        if st.button("Bỏ nháp"):
            if old.lecturer==new.lecturer:
                ss.reset_edit=old
            del ss.calendar_draft
            st.rerun()
    else:
        reset=ss.pop("reset_edit",None)
        if reset:
            ss.edit_code=reset.schedule_id
        catalog={r.schedule_id:f"{r.schedule_id} · {r.subject} · {r.cohort}" for r in rows}
        code=st.selectbox("Học phần và lớp",sorted(catalog),format_func=catalog.get,key="edit_code")
        part=sorted((r for r in rows if r.schedule_id==code),key=lambda r:(r.stt,r.group_label))
        if reset:
            ss["lesson_"+code]=part.index(reset)
        i=st.selectbox("Buổi cần đổi",range(len(part)),key="lesson_"+code,
            format_func=lambda j:f"Bài {part[j].stt} · Tổ {part[j].group_label} · {describe(part[j])}")
        old=part[i]
        st.write(f"{old.lecturer or 'Chưa có GV'} · {old.kind} · {old.hours:g} giờ · {describe(old)}")
        token=f"{code}_{i}_{len(history)}"
        if reset:
            ss.pop("day_"+token,None)
            ss.pop("shift_"+token,None)
            ss.edit_epoch=ss.get("edit_epoch",0)+1
        token+="_"+str(ss.get("edit_epoch",0))
        day=st.date_input("Ngày mới",old.session_date,min_value=FIRST,max_value=LAST,
                          format="DD/MM/YYYY",key="day_"+token)
        shift=st.selectbox("Ca mới",list(SHIFTS),index=list(SHIFTS).index(old.shift),key="shift_"+token)
        new=old._replace(session_date=day,shift=shift)
        if st.button("Lưu nháp và kiểm tra",type="primary",disabled=not day or old==new):
            ss.calendar_draft=(old,new)
            st.rerun()
    if history:
        st.subheader("Thay đổi đã duyệt trong phiên")
        for before,after in reversed(history):
            st.write(f"{before.schedule_id} · Bài {before.stt} · Tổ {before.group_label} · {describe(before)} → {describe(after)}")
        before,after=history[-1]
        count=ss.batch_sizes.get(len(history),1)
        if count>1:
            from batch import validate
            blocked=validate(rows,[(b,a) for a,b in history[-count:]],ss.busy,ss.locks,ss.policy)
            st.caption(f"Hoàn tác sẽ khôi phục cả nhóm {count} buổi.")
        else:
            blocked=checked(rows,after,before)
        if blocked:
            st.caption("Chưa thể hoàn tác · "+blocked[0])
        if st.button("Hoàn tác lần gần nhất",disabled=bool(draft or blocked)):
            ss.batch_sizes.pop(len(history),None)
            del history[-count:]
            ss.focus_day=before.session_date
            ss.edit_notice="Đã hoàn tác · "+describe(before)
            st.rerun()


def workload(rows, roster):
    result=[]
    for teacher in roster:
        part=[r for r in rows if r.lecturer==teacher]
        record={"Giảng viên":teacher,"Tổng giờ":sum(r.hours for r in part),
                "Mã lịch":len({r.schedule_id for r in part}),"Dòng theo tổ":len(part)}
        for kind in ("LT","TH","Seminar"):
            record[kind]=sum(r.hours for r in part if r.kind==kind)
        result.append(record)
    return sorted(result,key=lambda x:-x["Tổng giờ"])


def assign(rows,roster):
    import csv
    from io import StringIO
    ss=st.session_state
    st.title("Phân công giảng dạy")
    st.caption("Giờ theo tổ trong kỳ TEST · Chưa quy đổi định mức. Xem bản sao tại Phiên bản lịch.")
    if "edit_notice" in ss:
        st.success(ss.pop("edit_notice"))
    stats=workload(rows,roster)
    a,b,c=st.columns(3)
    a.metric("Giảng viên",len(roster))
    b.metric("Mã lịch",len({r.schedule_id for r in rows}))
    c.metric("Giờ theo tổ",f"{sum(r.hours for r in rows):,.0f}")
    with st.expander("Bảng giờ giảng và tải CSV"):
        st.dataframe(stats,hide_index=True,width="stretch")
        buf=StringIO()
        writer=csv.DictWriter(buf,fieldnames=list(stats[0]))
        writer.writeheader()
        writer.writerows(stats)
        st.download_button("Tải bảng giờ giảng",buf.getvalue().encode("utf-8-sig"),
                           "gio_giang_TEST.csv","text/csv")
    if ss.get("calendar_draft"):
        edit(rows,review_only=True)
        return
    teacher=st.selectbox("Giảng viên đang dạy",roster)
    part=[r for r in rows if r.lecturer==teacher]
    st.caption(f"{len(part)} dòng theo tổ · {sum(r.hours for r in part):g} giờ")
    if part:
        catalog={r.schedule_id:f"{r.schedule_id} · {r.subject} · {r.cohort}" for r in part}
        code=st.selectbox("Học phần và lớp",sorted(catalog),format_func=catalog.get,key="course_"+teacher)
        group=[r for r in part if r.schedule_id==code]
        i=st.selectbox("Buổi cần phân công",range(len(group)),key=f"assign_{teacher}_{code}_{len(ss.changes)}",
            format_func=lambda j:f"{describe(group[j])} · Bài {group[j].stt} · Tổ {group[j].group_label}")
        old=group[i]
        st.write(f"{old.kind} · {old.hours:g} giờ · {old.room}")
        totals={x["Giảng viên"]:x["Tổng giờ"] for x in stats}
        others=[k for k in roster if k!=teacher]
        others.sort(key=lambda k:(bool(checked(rows,old,old._replace(lecturer=k))),totals[k],k))
        target=st.selectbox("Giảng viên nhận buổi",others,
            format_func=lambda k:f"{k} · {totals[k]:g} giờ",key=f"target_{teacher}_{code}_{i}_{len(ss.changes)}")
        new=old._replace(lecturer=target)
        st.write(f"{teacher} từ {totals[teacher]:g} còn {totals[teacher]-old.hours:g} giờ · "
                 f"{target} từ {totals[target]:g} lên {totals[target]+old.hours:g} giờ")
        for msg in checked(rows,old,new):
            st.error(msg)
        st.caption("Chưa xác nhận chuyên môn, lịch bận ngoài hệ thống hoặc tuyến chưa khai báo.")
        if st.button("Xem trước phân công",type="primary"):
            ss.calendar_draft=(old,new)
            st.rerun()
    else:
        st.info("Giảng viên này chưa được phân công buổi nào.")
    if ss.changes:
        edit(rows,review_only=True)
