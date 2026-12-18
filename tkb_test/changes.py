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
    return f"{r.session_date:%d/%m/%Y} · {r.shift} · {r.room or 'Chưa có phòng'}"


def problems(rows,old,new):
    errors=[]
    if old not in rows or new!=old._replace(session_date=new.session_date,shift=new.shift):
        return ["Buổi gốc đã thay đổi. Hãy chọn lại."]
    if not new.session_date or not FIRST<=new.session_date<=LAST or new.shift not in SHIFTS:
        return ["Chọn ngày và ca trong kỳ thử nghiệm."]
    if old==new:
        return ["Chưa thay đổi ngày hoặc ca."]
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
    return errors


def edit(rows):
    ss=st.session_state
    history=ss.changes
    st.title("Điều chỉnh lịch")
    st.caption("Chỉ đổi ngày và ca trong phiên TEST. Đăng xuất hoặc tải lại trang sẽ mất các thay đổi.")
    if "edit_notice" in ss:
        st.success(ss.pop("edit_notice"))
    draft=ss.get("calendar_draft")
    if draft:
        old,new=draft
        st.subheader("Đối chiếu bản nháp")
        st.write(f"{old.schedule_id} · {old.subject} · {old.cohort} · Bài {old.stt} · Tổ {old.group_label}")
        st.write("**Hiện tại**　"+describe(old))
        st.write("**Đề xuất**　"+describe(new))
        errors=problems(rows,old,new)
        for message in errors:
            st.error(message)
        if not errors:
            st.info("Chưa thấy trùng giảng viên, phòng hoặc tổ theo mã TEST. Chưa kiểm tra lịch bận, thứ tự bài, hạn và thời gian di chuyển.")
        if st.button("Duyệt thử",type="primary",disabled=bool(errors)) and not problems(rows,old,new):
            history.append(draft)
            del ss.calendar_draft
            ss.edit_notice="Đã cập nhật lịch TEST · "+describe(new)
            ss.focus_day=new.session_date
            st.rerun()
        if st.button("Bỏ nháp"):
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
        if st.button("Hoàn tác lần gần nhất",disabled=bool(draft)):
            before,_=history.pop()
            ss.focus_day=before.session_date
            ss.edit_notice="Đã hoàn tác · "+describe(before)
            st.rerun()
