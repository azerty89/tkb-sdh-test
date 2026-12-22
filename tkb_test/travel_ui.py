"""Session-only preview for the four-sheet TEST import."""
from collections import Counter
from hashlib import sha256
from itertools import combinations
import streamlit as st
import trip_solver as ts
from academic_test import table

def preview(rows,plan):
    st.subheader("Tối ưu chuyến công tác")
    if not plan.get("pools") or "blocked" not in plan:
        st.info("Tải lại tệp phân công 4 sheet để nhận quy tắc và danh sách giảng viên.")
        return rows,plan
    by={ts.key(x):x for x in rows}
    codes=sorted({x.schedule_id for x in rows})
    sites=sorted({ts.city(plan,x) for x in rows})
    if "" in sites:
        st.warning("Hãy bổ sung địa phương trước khi gom chuyến.")
        return rows,plan
    def label(k):
        info=plan["courses"][k]
        return f'{k} · {info["subject"]} · {info["cohort"]}'
    scope=st.radio("Phạm vi",["Toàn kỳ","Theo địa phương","Chọn nhiều môn"],horizontal=True)
    if scope=="Theo địa phương":
        places=st.multiselect("Địa phương",sites)
        codes=[k for k in codes if plan["courses"][k]["location"] in places]
    if scope=="Chọn nhiều môn":codes=st.multiselect("Học phần và lớp",codes,format_func=label)
    def describe(r):return f"{r.session_date:%d/%m/%Y} · {r.shift} · {r.lecturer}"
    locked={k for k in by if k[0] not in codes}
    locked.update(st.multiselect("Khóa thêm buổi",list(k for k in by if k not in locked),
        format_func=lambda k:f"{describe(by[k])} · {label(k[0])} · Bài {k[1]} · {k[2]}"))
    st.caption(f"{len(rows)-len(locked)} lượt có thể xếp lại · {len(locked)} lượt giữ nguyên. Chỉ tính chuyến trong phạm vi đã chọn. Kiểm tra xung đột trên toàn kỳ.")
    sub=st.checkbox("Cho phép đổi giữa các giảng viên được phân công cho cùng bài",not plan.get("manual_assignment",False))
    saved_limits=ts.limits(plan)
    with st.expander("Thời gian đi đường, giới hạn và chi phí"):
        home=st.selectbox("Nơi xuất phát",sorted(set(sites+["Hà Nội"])),index=sorted(set(sites+["Hà Nội"])).index("Hà Nội"))
        cap=st.number_input("Tối đa số ca mỗi người mỗi ngày",1,5,saved_limits["cap"])
        span=st.number_input("Số ngày tối đa để tính chung một chuyến",1,30,5)
        wait=st.number_input("Số ngày trống được nối giữa hai ngày dạy",0,7,0)
        minutes=st.number_input("Số phút tối thiểu giữa hai nơi dạy khác nhau",0,2880,saved_limits["minutes"])
        routes={}
        if st.checkbox("Đặt thời gian theo tuyến hai chiều",bool(saved_limits["routes"])):
            for a,b in combinations(sites,2):
                routes[a,b]=st.number_input(f"{a} ↔ {b} (phút)",0,2880,saved_limits["routes"].get((a,b),minutes))
        fare=st.number_input("Chi phí mỗi chuyến (đ)",0,100000000,0)
        perday=st.number_input("Phụ cấp mỗi ngày đi tỉnh (đ)",0,100000000,0)
    cfg=dict(home=home,cap=cap,span=span,wait=wait,minutes=minutes,routes=routes,fare=fare,perday=perday,sub=sub)
    st.caption(f"Tối đa {cap} ca/ngày · mặc định {minutes} phút đổi địa phương · gom tối đa {span} ngày/chuyến. Ngày công tác ước tính từ ngày dạy đầu đến cuối, chưa tính hành trình đi và về. Mỗi lượt theo tổ chiếm một ca. Hãy kiểm tra ghi chú tự do trong Excel.")
    token=sha256(repr((rows,plan,cfg,sorted(locked),sorted(codes))).encode()).hexdigest()
    if st.button("Tạo phương án",disabled=len(locked)==len(rows),type="primary"):
        st.session_state.pop("pick_"+token,None)
        with st.spinner("Đang kiểm tra ca, phòng, lớp, lịch bận và ghép chuyến…"):
            try:st.session_state.travel_result=(token,ts.solve(rows,plan,cfg,locked))
            except ImportError:
                st.error("Máy chủ chưa tải được OR-Tools. Lịch chung được giữ nguyên.")
                return rows,plan
    saved,result=st.session_state.get("travel_result",(None,None))
    if token!=saved:return rows,plan
    if not result:
        st.warning("Chưa tìm được lịch phù hợp. Hãy mở rộng phạm vi hoặc kiểm tra các buổi khóa.")
        return rows,plan
    original="Giữ lịch đầu vào"
    choices={original:rows,**result}
    errors={k:ts.validate(v,plan,cfg,rows,locked) for k,v in choices.items()}
    def subset(v):
        return ts.ordered([x for x in v if x.schedule_id in codes])
    stats={k:ts.metrics(subset(v),plan,cfg) for k,v in choices.items()}
    def rank(k):
        m=stats[k]
        return (m["Vượt hạn"],m["Chuyến"],m["Ngày người đi tỉnh"],not k.startswith("Gom chuyến"))
    best=min(result,key=rank)
    st.subheader("Kết quả gom chuyến")
    controls=st.container()
    with controls.expander("So sánh và chọn phương án khác"):
        name=st.radio("Lịch hiển thị",[best]+[k for k in choices if k!=best],key="pick_"+token)
        table([{"Phương án":k,**stats[k],"Vi phạm toàn kỳ":sum(errors[k].values())}
               for k in choices],"So_sanh_chuyen")
    chosen=choices[name]
    part=subset(chosen)
    changed=[x for x in part if x!=by[ts.key(x)]]
    st.caption(f"{name} · Bản xem trước chưa lưu · {len(codes)} học phần/lớp · {len(part)} lượt · {len(changed)} lượt đổi")
    cols=st.columns(3)
    for col,k in zip(cols,["Chuyến","Ngày người đi tỉnh","Chuyến nhiều môn"]):
        col.metric(k,f"{stats[original][k]} → {stats[name][k]}")
    if not changed:
        st.info("Lịch hiển thị trùng với lịch đầu vào.")
    if stats[name]["Vượt hạn"]:
        st.warning(f'{stats[name]["Vượt hạn"]} lượt vượt hạn kết thúc.')
    tt=ts.trips(part,plan,cfg)
    for t in tt:
        if len(t["codes"])>1:
            st.success(f'{t["teacher"]} · {t["site"]} · {t["first"]:%d/%m/%Y} – {t["last"]:%d/%m/%Y} · '+ " + ".join(sorted(t["codes"])))
    st.markdown("**Lịch sau xếp**" if name!=original else "**Lịch đầu vào**")
    def detail(x):
        course=plan["courses"][x.schedule_id]
        return {"Thứ":("T2","T3","T4","T5","T6","T7","CN")[x.session_date.weekday()],
            "Ngày":x.session_date.strftime("%d/%m/%Y"),"Ca":x.shift,"Giảng viên":x.lecturer,
            "Mã lịch":x.schedule_id,"Bài":x.stt,"Tổ":x.group_label,
            "Trước khi đổi":describe(by[ts.key(x)]) if x!=by[ts.key(x)] else "Giữ nguyên",
            "Học phần":course["subject"],"Tên bài":course.get("titles",{}).get(str(x.stt),""),
            "Phòng":x.room}
    st.dataframe([detail(x) for x in part],hide_index=True,height=min(840,42+35*len(part)))
    from terms import workbook
    st.download_button("Tải Excel phạm vi đã chọn",workbook(part),"Lich_gom_chuyen.xlsx",key="scope_"+token)
    if errors[name]:
        st.warning("Toàn kỳ (gồm cả buổi đã khóa) · "+" · ".join(f"{k} ({v})" for k,v in errors[name].items()))
    if tt:
        with st.expander("Hành trình từng giảng viên"):
            table([{"Giảng viên":t["teacher"],"Nơi dạy":t["site"],"Từ":t["first"],"Đến":t["last"],
                "Ngày":t["duration"],"Chờ":t["idle"],"Giờ giảng":t["hours"],"Học phần":" / ".join(map(label,sorted(t["codes"]))),
                "Dự toán (đ)":fare+perday*t["duration"]} for t in tt],"Hanh_trinh")
    if changed:
        with st.expander(f"{len(changed)} lượt thay đổi"):
            table([{"Môn":label(r.schedule_id),"Bài":r.stt,"Tổ":r.group_label,"Trước":describe(by[ts.key(r)]),"Sau":describe(r)}
                   for r in changed],"Thay_doi")
    if chosen!=rows:
        st.caption("Khi lưu, giới hạn ca và thời gian di chuyển sẽ áp dụng cho cả kỳ, kể cả khi điều chỉnh từng học phần.")
    return chosen,dict(plan,travel_limits=ts.save_limits(cfg),late=dict(Counter(x.schedule_id for x in chosen if ts.late(plan,x))))
