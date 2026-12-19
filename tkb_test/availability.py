"""Session-only TEST availability and bounded alternatives for one row."""
from datetime import timedelta
from synthetic import SHIFTS

ALL="Cả ngày"


def busy_at(row,blocks):
    start,end=SHIFTS[row.shift]
    for teacher,day,shift in blocks:
        if row.lecturer!=teacher or row.session_date!=day:
            continue
        if shift==ALL:
            return True
        a,b=SHIFTS[shift]
        if max(start,a)<min(end,b):
            return True
    return False


def options(rows,old,blocks,locks,radius=7,keep_shift=True,weekend=False,policy=None):
    from changes import FIRST,LAST,identity,problems
    if identity(old) in locks:
        return []
    result=[]
    begin,end=SHIFTS[old.shift]
    for delta in range(-radius,radius+1):
        day=old.session_date+timedelta(days=delta)
        if not FIRST<=day<=LAST or (day.weekday()>=5 and not weekend):
            continue
        for shift,(a,b) in SHIFTS.items():
            if (keep_shift and shift!=old.shift) or b-a<end-begin:
                continue
            new=old._replace(session_date=day,shift=shift)
            if not problems(rows,old,new,blocks,locks,policy):
                rank=(abs(delta),shift!=old.shift,delta<0,abs(a-begin))
                result.append((rank,new))
    return [r for _,r in sorted(result,key=lambda p:p[0])]


def label(r):
    return f"{r.schedule_id} · Bài {r.stt} · Tổ {r.group_label} · {r.session_date:%d/%m} · {r.shift} · {r.lecturer}"


def show(rows,roster):
    import streamlit as st
    from changes import FIRST,LAST,identity,edit,describe
    ss=st.session_state
    blocks,locks=ss.busy,ss.locks
    st.title("Xếp lại lịch")
    st.caption("TEST · Tìm ca thay thế từng buổi hoặc theo nhóm, giữ nguyên giảng viên và phòng. Khóa và lịch bận chỉ lưu trong phiên.")
    if "edit_notice" in ss:
        st.success(ss.pop("edit_notice"))
    impacted=[r for r in rows if busy_at(r,blocks)]
    a,b,c=st.columns(3)
    a.metric("Lịch bận",len(blocks))
    b.metric("Buổi bị ảnh hưởng",len(impacted))
    c.metric("Buổi đã khóa",len(locks))
    with st.expander("Khai báo lịch bận",expanded=not blocks):
        teacher=st.selectbox("Giảng viên bận",roster)
        day=st.date_input("Ngày bận",ss.clock.date() if "clock" in ss and FIRST<=ss.clock.date()<=LAST else FIRST,
                          min_value=FIRST,max_value=LAST,format="DD/MM/YYYY")
        shift=st.selectbox("Thời gian bận",[ALL,*SHIFTS])
        block=(teacher,day,shift)
        if st.button("Thêm lịch bận",disabled=not day or block in blocks):
            blocks.add(block)
            st.rerun()
    if blocks:
        with st.expander("Xem và xóa lịch bận"):
            for teacher,day,shift in sorted(blocks):
                if st.button(f"Xóa · {teacher} · {day:%d/%m/%Y} · {shift}"):
                    blocks.remove((teacher,day,shift))
                    st.rerun()
    if locks:
        with st.expander("Quản lý buổi đã khóa"):
            for r in rows:
                if identity(r) in locks and st.button("Mở khóa · "+label(r)):
                    locks.remove(identity(r))
                    st.rerun()
    if impacted:
        st.warning("Các buổi dưới đây vẫn trùng lịch bận cho tới khi duyệt phương án khác.")
        for r in impacted:
            st.write(("🔒 " if identity(r) in locks else "• ")+label(r))
    if ss.get("calendar_draft"):
        edit(rows,review_only=True)
        return
    if impacted and st.toggle("Xếp lại hàng loạt"):
        import batch
        batch.show(rows,impacted)
        if ss.changes:
            edit(rows,review_only=True)
        return
    st.subheader("Chọn buổi cần xếp lại")
    if impacted and st.checkbox("Chỉ xem buổi bị ảnh hưởng",True):
        pool=impacted
    else:
        catalog={r.schedule_id:f"{r.schedule_id} · {r.subject} · {r.cohort}" for r in rows}
        code=st.selectbox("Học phần",sorted(catalog),format_func=catalog.get)
        pool=[r for r in rows if r.schedule_id==code]
    by_key={identity(r):r for r in pool}
    key=st.selectbox("Buổi giảng",list(by_key),format_func=lambda k:label(by_key[k]))
    old=by_key[key]
    st.write(f"{old.subject} · {old.cohort} · {old.room} · {old.hours:g} giờ")
    if key in locks:
        st.info("Buổi này đang khóa. Mở khóa để đổi lịch hoặc người dạy.")
        if st.button("Mở khóa buổi này"):
            locks.remove(key)
            st.rerun()
    else:
        if st.button("Khóa buổi này"):
            locks.add(key)
            st.rerun()
        radius=st.select_slider("Tìm trước và sau ngày gốc (ngày)",options=[3,7,14,30],value=14)
        same=st.checkbox("Giữ nguyên ca",True)
        weekend=st.checkbox("Cho phép thứ Bảy và Chủ nhật")
        choices=options(rows,old,blocks,locks,radius,same,weekend,ss.policy)
        st.caption("Ưu tiên ngày gần nhất, cùng ca, rồi ngày sau. Loại ca ngắn hơn ca gốc. Áp dụng quy tắc chặn duyệt đã lưu.")
        if choices:
            st.success(f"Tìm thấy {len(choices)} phương án theo điều kiện TEST.")
            idx=st.selectbox("Ca thay thế",range(len(choices)),format_func=lambda i:describe(choices[i]))
            if st.button("Xem trước phương án",type="primary"):
                ss.calendar_draft=(old,choices[idx])
                st.rerun()
        else:
            st.info("Không có ca phù hợp. Thử mở rộng khoảng ngày hoặc bỏ chọn giữ nguyên ca.")
    if ss.changes:
        edit(rows,review_only=True)
