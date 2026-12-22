"""Version-bound Excel calendar edits. No shared writes until confirmation."""
from collections import Counter
from datetime import date
from hashlib import sha256
import json
import streamlit as st
import trip_solver as ts
from synthetic import SHIFTS
from intake import overlaps,value

EDIT="Điều chỉnh lịch"
ASSIGN="Phân công giảng dạy"
AUTO="Xếp lại lịch"
EXPORT="Báo cáo & xuất lịch"

def check(rows,old,new,plan):
    errors=set()
    if not value(new.room) or not value(new.lecturer):
        errors.add("Thiếu phòng hoặc giảng viên.")
    if old._replace(session_date=new.session_date,shift=new.shift,room=new.room,lecturer=new.lecturer)!=new:
        errors.add("Sai định danh buổi.")
    if plan:
        if new.lecturer not in ts.pool(plan,old):errors.add("Ngoài danh sách được phân công.")
        if new.shift not in ts.slots(plan,new,new.session_date) or not ts.free(plan,new):
            errors.add("Trùng ngày nghỉ, lịch bận hoặc ca không được phép.")
    cfg=ts.limits(plan)
    same=[new]
    for r in rows:
        if r==old:continue
        if r.schedule_id==new.schedule_id and not (plan and (ts.flexible(plan,r) or ts.flexible(plan,new))) and ((r.stt<new.stt and ts.end(r)>ts.stamp(new)) or
            (r.stt>new.stt and ts.stamp(r)<ts.end(new))):
            errors.add("Sai thứ tự bài trong học phần.")
        if r.lecturer.casefold()==new.lecturer.casefold():
            if r.session_date==new.session_date:same.append(r)
            if plan and ts.missing_time(plan,cfg,new,r):
                errors.add("Trùng giờ hoặc thiếu thời gian di chuyển.")
        if r.session_date!=new.session_date or not overlaps(r.shift,new.shift):continue
        if r.lecturer.casefold()==new.lecturer.casefold():errors.add(f"Trùng giảng viên. {new.lecturer} đang dạy {r.schedule_id} · Bài {r.stt} · Tổ {r.group_label} · {r.session_date:%d/%m/%Y} · {r.shift}. Chọn ca không chồng giờ.")
        if r.room.casefold()==new.room.casefold():errors.add("Trùng phòng.")
        if r.cohort.casefold()==new.cohort.casefold() and ((r.schedule_id,r.stt)!=(new.schedule_id,new.stt)
                or "chung" in (r.group_label.casefold(),new.group_label.casefold())):
            errors.add("Trùng lớp.")
    if len(same)>cfg["cap"]:errors.add(f'Vượt {cfg["cap"]} ca/ngày.')
    return sorted(errors)

def publish(head,changed,plan,title,button="Duyệt và lưu lịch cho toàn bộ TEST",planning=False,future=False):
    import academic_test,planning17
    from terms import collisions,decode
    if not planning and not future:
        issue=planning17.protect(decode(head["records"]),changed,academic_test.load()["items"])
        if issue:
            st.error(issue)
            return
    conflict=next((c for c in collisions(changed) if c["Trùng"]=="Giảng viên"),None)
    if conflict:
        st.error("Chưa thể lưu. Một giảng viên không thể dạy hai tổ chồng giờ.")
        st.dataframe([conflict],hide_index=True)
        st.button(button,disabled=True)
        return
    from terms import encode,call,db
    rev=head["rev"]
    records=encode(changed)
    body=json.dumps([records,plan],ensure_ascii=False).encode()
    if len(body)>1000000 or len(json.dumps(plan,ensure_ascii=False).encode())>=500000:
        st.error("Dữ liệu vượt giới hạn lưu phiên bản.")
        return
    if planning:st.info(f"Lưu kế hoạch #{rev+1} · Giữ nguyên toàn bộ ngày, ca và người dạy trên lịch đã duyệt.")
    elif future:st.warning(f"Duyệt lịch mới #{rev+1} với hồ sơ riêng. Có thể khôi phục bản #{rev}.")
    else:st.info(f"Bản đề xuất từ #{rev} → #{rev+1}. Giữ hồ sơ, điểm danh và công việc. Có thể khôi phục lịch trước.")
    title=st.text_input("Tên phiên bản",title[:80],max_chars=80).strip()
    staff=st.session_state.get("staff_id")
    actor=staff or st.text_input("Tên người thực hiện (bắt buộc)",max_chars=55).strip()
    if not actor or not title:
        st.warning("Điền tên phiên bản và người thực hiện trước khi lưu.")
        st.button(button,disabled=True,type="primary")
        return
    token=sha256(body+repr((rev,actor,title)).encode()).hexdigest()
    ok=st.checkbox(f"Tôi đã kiểm tra và đồng ý lưu bản #{rev+1} cho toàn bộ TEST",key="accept"+token)
    if st.button(button,key="publish"+token,disabled=not ok,type="primary"):
        try:
            if not planning and not future:
                issue=planning17.protect(decode(head["records"]),changed,academic_test.load()["items"])
                if issue:
                    st.error(issue)
                    return
            result=call("term_new" if future else "term_edit",base=rev,editor=actor if staff else "Tự khai · "+actor,
                        label=title,records=records,plan=plan)
            if result["rev"]!=rev+1:raise db.SyncError
            saved=call("term_head")
            if saved["rev"]!=rev+1 or saved.get("records")!=records or saved.get("plan")!=plan:
                raise db.SyncError
        except (db.Conflict,OSError):
            st.error("Chưa xác nhận lưu. Bấm Cập nhật lịch chung để kiểm tra phiên bản trước khi thử lại.")
            return
        st.session_state.term_notice=f"Đã lưu và kiểm tra #{rev+1} · {title}"
        if future:st.session_state["_future"]=False
        st.session_state["_resume"]=(rev+1,st.session_state.get(f"term_page_{rev}"),st.session_state.get("_course"))
        st.rerun()

def render(head,rows,page):
    if page==EXPORT:
        import reports
        reports.show(rows,f'#{head["rev"]} · {head["label"]}',head.get("plan"))
        return
    import planning17 as pl
    if page==ASSIGN:
        pl.assignments(head,rows)
        if st.button("Chuyển sang xếp lịch",disabled=bool(st.session_state.get("_asdraft"))):
            st.session_state["_go17"]=AUTO
            st.rerun()
        return
    st.title(page)
    if page==AUTO:
        from travel_ui import preview
        from terms import workbook
        work,plan,future=pl.workspace(head,rows)
        new,updated=preview(work,plan,future=future)
        if new!=work or updated!=plan:
            st.download_button("Tải lịch đề xuất toàn kỳ",workbook(new),f'De_xuat_tu_{head["rev"]}.xlsx')
            publish(head,new,updated,f'Xếp lại từ #{head["rev"]}',future=future)
    else:
        import course_grid
        course_grid.render(head,rows,page)
