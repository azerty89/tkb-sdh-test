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
        if r.schedule_id==new.schedule_id and ((r.stt<new.stt and ts.end(r)>ts.stamp(new)) or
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

def edit(head,rows,page):
    from terms import clean
    plan=head.get("plan") or {}
    labels={x.schedule_id:f"{x.subject} · {x.cohort} · {x.schedule_id}" for x in rows}
    code=st.selectbox("Học phần và lớp",sorted(labels),format_func=labels.get)
    def desc(x):return f"{x.session_date:%d/%m/%Y} · {x.shift} · {x.lecturer} · {x.room}"
    old=st.selectbox("Chọn buổi",[x for x in rows if x.schedule_id==code],
        format_func=lambda x:f"Bài {x.stt} · Tổ {x.group_label} · {desc(x)}")
    prefix=sha256(repr((head["rev"],old,page)).encode()).hexdigest()
    if page==ASSIGN:
        names=list(dict.fromkeys([old.lecturer]+(ts.pool(plan,old) if plan else sorted({x.lecturer for x in rows}))))
        if len(names)==1:st.info("Bài này chỉ có một giảng viên trong danh sách phân công.")
        new=old._replace(lecturer=st.selectbox("Giảng viên phụ trách",names,key=prefix+"teacher"))
    else:
        d=st.date_input("Ngày mới",old.session_date,min_value=date(1901,1,1),max_value=date(2099,12,31),format="DD/MM/YYYY",key=prefix+"day")
        shift=st.selectbox("Ca mới",list(SHIFTS),index=list(SHIFTS).index(old.shift),key=prefix+"shift")
        room=st.text_input("Phòng học",old.room,key=prefix+"room",max_chars=300)
        if not d:return
        try:room=value(room) if room==old.room else value(clean(room))
        except ValueError:
            st.error("Tên phòng không hợp lệ.")
            return
        new=old._replace(session_date=d,shift=shift,room=room)
    st.caption("Kiểm tra tối đa 2 ca/ngày. Lịch phân công 4 sheet dùng khoảng cách 8 giờ giữa hai địa phương." if plan else "Tối đa 2 ca/ngày. Lịch 1 sheet thiếu thông tin lịch bận và di chuyển.")
    if new==old:return
    st.text("Trước · "+desc(old))
    st.text("Sau · "+desc(new))
    errors=check(rows,old,new,plan)
    for error in errors:st.error(error)
    if errors:return
    changed=ts.ordered([new if x==old else x for x in rows])
    if plan:
        plan=dict(plan,late=dict(Counter(x.schedule_id for x in changed if ts.late(plan,x))))
        if ts.late(plan,new):st.warning("Buổi này vượt hạn dự kiến của học phần.")
    publish(head,changed,plan,f"{page} · {code} · Bài {old.stt} · {old.group_label}")

def publish(head,changed,plan,title,button="Lưu lịch đề xuất cho toàn bộ TEST"):
    from terms import collisions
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
    st.info(f"Bản đề xuất từ #{rev} → #{rev+1}. Giữ hồ sơ, điểm danh và công việc. Có thể khôi phục lịch trước.")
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
            result=call("term_edit",base=rev,editor=actor if staff else "Tự khai · "+actor,
                        label=title,records=records,plan=plan)
            if result["rev"]!=rev+1:raise db.SyncError
            saved=call("term_head")
            if saved["rev"]!=rev+1 or saved.get("records")!=records or saved.get("plan")!=plan:
                raise db.SyncError
        except (db.Conflict,OSError):
            st.error("Chưa xác nhận lưu. Bấm Cập nhật lịch chung để kiểm tra phiên bản trước khi thử lại.")
            return
        st.session_state.term_notice=f"Đã lưu và kiểm tra lịch chung #{rev+1} · {title}"
        st.session_state["_resume"]=(rev+1,st.session_state.get(f"term_page_{rev}"),st.session_state.get("_course"))
        st.rerun()

def render(head,rows,page):
    if page==EXPORT:
        import reports
        reports.show(rows,f'#{head["rev"]} · {head["label"]}',head.get("plan"))
        return
    st.title(page)
    if page==AUTO:
        if not (head.get("plan") or {}).get("pools"):
            st.info("Cần tệp phân công 4 sheet để xếp tự động. Có thể đổi từng buổi trong Điều chỉnh lịch.")
            return
        from travel_ui import preview
        from terms import workbook,plan_summary
        new,plan=preview(rows,head["plan"])
        if new!=rows:
            with st.expander("Thông tin toàn kỳ"):
                plan_summary(plan)
            st.download_button("Tải lịch đề xuất toàn kỳ",workbook(new),f'De_xuat_tu_{head["rev"]}.xlsx')
            publish(head,new,plan,f'Xếp lại từ #{head["rev"]}')
    else:
        import course_grid
        course_grid.render(head,rows,page)
