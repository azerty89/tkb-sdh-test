"""Optional session-only TEST rules. No real deadlines or locations are inferred."""
from synthetic import SHIFTS

OFF="Tắt"
WARN="Cảnh báo"
STOP="Chặn duyệt"
MODES=[OFF,WARN,STOP]


def moment(r):
    return r.session_date,SHIFTS[r.shift][0]


def check(row,others,config):
    errors,notes=[],[]
    order,mode,deadline=config["courses"].get(row.schedule_id,(OFF,OFF,None))
    def add(level,text):
        if level!=OFF:
            (errors if level==STOP else notes).append(text)
    if deadline and row.session_date>deadline:
        add(mode,f"Quá hạn {deadline:%d/%m/%Y} · {(row.session_date-deadline).days} ngày")
    for other in others:
        if row==other:
            continue
        if (order!=OFF and row.schedule_id==other.schedule_id and row.stt!=other.stt
                and (row.group_label==other.group_label or "Chung" in (row.group_label,other.group_label))
                and (row.stt-other.stt)*((moment(row)>moment(other))-(moment(row)<moment(other)))<=0):
            add(order,f"Sai thứ tự với bài {other.stt} · tổ {other.group_label} · {other.session_date:%d/%m} {other.shift}")
        if not row.lecturer or row.lecturer!=other.lecturer or row.session_date!=other.session_date or row.room==other.room:
            continue
        a,b=sorted((row,other),key=moment)
        gap=SHIFTS[b.shift][0]-SHIFTS[a.shift][1]
        if gap<0:
            continue
        route=(a.room,b.room)
        if route not in config["routes"]:
            notes.append(f"Chưa khai báo {a.room} → {b.room} · cách nhau {gap} phút")
        else:
            minutes,level=config["routes"][route]
            if gap<minutes:
                add(level,f"{a.room} → {b.room} cần {minutes} phút, chỉ có {gap} phút")
    return errors,notes


def audit(rows,config):
    for row in rows:
        for level,messages in zip([STOP,WARN],check(row,rows,config)):
            for message in messages:
                yield {"Mức":level,"Mã lịch":row.schedule_id,"Bài":row.stt,"Tổ":row.group_label,
                       "Ngày":row.session_date,"Ca":row.shift,"GV":row.lecturer,"Chi tiết":message}


def preview(rows,plan,config):
    import streamlit as st
    from changes import apply_history
    final=apply_history(rows,plan)
    for _,r in plan:
        for message in check(r,final,config)[1]:
            st.warning(f"{r.schedule_id} · Bài {r.stt} · {message}")
    st.caption("Chỉ xét quy tắc đã khai báo. Chưa xác minh tuyến thực tế, ngày nghỉ hoặc điều kiện riêng của trường.")


def show(rows):
    import streamlit as st
    from changes import FIRST,LAST
    cfg=st.session_state.policy
    st.title("Quy tắc xếp lịch")
    st.caption("TEST · Áp dụng cho đề xuất mới trong phiên. Lịch đã duyệt chỉ được rà soát, không tự thay đổi.")
    catalog={r.schedule_id:f"{r.schedule_id} · {r.subject} · {r.cohort}" for r in rows}
    with st.expander("Thứ tự bài và hạn học phần",expanded=True):
        k=st.selectbox("Mã lịch",sorted(catalog),format_func=catalog.get)
        order,mode,deadline=cfg["courses"].get(k,(OFF,OFF,None))
        with st.form("rule_"+k):
            order=st.selectbox("Thứ tự bài theo số bài",MODES,index=MODES.index(order))
            st.caption("Chỉ so sánh trong cùng mã lịch với cùng tổ hoặc buổi học chung.")
            mode=st.selectbox("Hạn kết thúc",MODES,index=MODES.index(mode))
            deadline=st.date_input("Ngày hạn theo lịch TEST",deadline,min_value=FIRST,max_value=LAST,format="DD/MM/YYYY")
            if st.form_submit_button("Lưu quy tắc học phần"):
                if mode!=OFF and not deadline:
                    st.error("Chọn ngày hạn hoặc tắt kiểm tra hạn.")
                else:
                    if order==mode==OFF:
                        cfg["courses"].pop(k,None)
                    else:
                        cfg["courses"][k]=(order,mode,deadline if mode!=OFF else None)
                    st.success("Đã lưu "+k)
        for key,(order,mode,day) in sorted(cfg["courses"].items()):
            st.write(f"{key} · Thứ tự {order} · Hạn {mode} "+(day.strftime("%d/%m/%Y") if day else ""))
    with st.expander("Di chuyển giữa các phòng"):
        st.caption("Khoảng cách tối thiểu giữa hai ca cùng ngày của một giảng viên. Mỗi chiều khai báo riêng.")
        rooms=sorted({r.room for r in rows if r.room})
        a=st.selectbox("Phòng đi",rooms)
        b=st.selectbox("Phòng đến",[x for x in rooms if x!=a])
        minutes,level=cfg["routes"].get((a,b),(0,WARN))
        with st.form("route_"+a+"_"+b):
            minutes=st.number_input("Số phút tối thiểu",0,1440,minutes)
            level=st.selectbox("Mức kiểm tra",MODES,index=MODES.index(level))
            if st.form_submit_button("Lưu tuyến"):
                if level==OFF:
                    cfg["routes"].pop((a,b),None)
                else:
                    cfg["routes"][a,b]=(minutes,level)
                st.success("Đã cập nhật tuyến")
        for (x,y),(mins,m) in sorted(cfg["routes"].items()):
            st.write(f"{x} → {y} · {mins} phút · {m}")
    st.subheader("Rà soát lịch hiện tại")
    missing=[k for k in catalog if cfg["courses"].get(k,(OFF,OFF,None))[1]==OFF]
    st.caption(f"{len(missing)}/32 mã chưa kiểm tra hạn · {len(cfg['routes'])} chiều di chuyển đã khai báo. Một cặp có thể xuất hiện ở cả hai buổi.")
    findings=list(audit(rows,cfg))
    if findings:
        if st.checkbox("Chỉ xem lỗi chặn duyệt"):
            findings=[x for x in findings if x["Mức"]==STOP]
        if findings:
            st.dataframe(findings,hide_index=True,width="stretch")
        else:
            st.info("Chưa có lỗi chặn duyệt theo cấu hình.")
    else:
        st.info("Không có cảnh báo theo cấu hình hiện tại.")
