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
    st.caption(f"{len(rows)-len(locked)} lượt có thể xếp lại · {len(locked)} lượt giữ nguyên. So sánh tính trên toàn kỳ.")
    sub=st.checkbox("Cho phép đổi giữa các giảng viên được phân công cho cùng bài",True)
    with st.expander("Thời gian đi đường, giới hạn và chi phí"):
        home=st.selectbox("Nơi xuất phát",sorted(set(sites+["Hà Nội"])),index=sorted(set(sites+["Hà Nội"])).index("Hà Nội"))
        cap=st.number_input("Tối đa số ca mỗi người mỗi ngày",1,5,2)
        span=st.number_input("Số ngày tối đa để tính chung một chuyến",1,30,5)
        wait=st.number_input("Số ngày trống được nối giữa hai ngày dạy",0,7,0)
        minutes=st.number_input("Số phút tối thiểu giữa hai nơi dạy khác nhau",0,2880,480)
        routes={}
        if st.checkbox("Đặt thời gian theo tuyến hai chiều"):
            for a,b in combinations(sites,2):
                routes[a,b]=st.number_input(f"{a} ↔ {b} (phút)",0,2880,minutes)
        fare=st.number_input("Chi phí mỗi chuyến (đ)",0,100000000,0)
        perday=st.number_input("Phụ cấp mỗi ngày đi tỉnh (đ)",0,100000000,0)
    cfg=dict(home=home,cap=cap,span=span,wait=wait,minutes=minutes,routes=routes,fare=fare,perday=perday,sub=sub)
    st.caption(f"Tối đa {cap} ca/ngày · mặc định {minutes} phút đổi địa phương · gom tối đa {span} ngày/chuyến. Ngày công tác ước tính từ ngày dạy đầu đến cuối, chưa tính hành trình đi và về. Mỗi lượt theo tổ chiếm một ca. Hãy kiểm tra ghi chú tự do trong Excel.")
    token=sha256(repr((rows,plan,cfg,sorted(locked))).encode()).hexdigest()
    if st.button("Tạo phương án",disabled=len(locked)==len(rows),type="primary"):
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
    table([{"Phương án":k,**ts.metrics(v,plan,cfg),"Vi phạm":sum(errors[k].values())} for k,v in choices.items()],"So_sanh_chuyen")
    st.caption("Mốc so sánh xử lý xung đột trong phạm vi đã chọn. Hạn kết thúc là cảnh báo riêng. Dự toán bằng 0 nếu chưa nhập đơn giá. Thuật toán tìm phương án trong thời gian giới hạn.")
    name=st.radio("Chọn lịch để xem và xuất",list(choices),key="pick_"+token)
    chosen=choices[name]
    if errors[name]:
        st.warning("Còn vi phạm trên toàn lịch · "+" · ".join(f"{k} ({v})" for k,v in errors[name].items()))
    tt=ts.trips(chosen,plan,cfg)
    with st.expander("Hành trình từng giảng viên",expanded=True):
        person=st.selectbox("Lọc giảng viên",[None]+sorted({t["teacher"] for t in tt}),format_func=lambda t:t or "Tất cả")
        table([{"Giảng viên":t["teacher"],"Nơi dạy":t["site"],"Từ":t["first"],"Đến":t["last"],
                "Ngày":t["duration"],"Chờ":t["idle"],"Giờ giảng":t["hours"],"Học phần":" / ".join(map(label,sorted(t["codes"]))),
                "Dự toán (đ)":fare+perday*t["duration"]} for t in tt if not person or person==t["teacher"]],"Hanh_trinh")
    changes=[{"Môn":label(r.schedule_id),"Bài":r.stt,"Tổ":r.group_label,"Trước":describe(by[ts.key(r)]),"Sau":describe(r)}
             for r in chosen if r!=by[ts.key(r)]]
    if changes:
        with st.expander(f"{len(changes)} lượt thay đổi"):table(changes,"Thay_doi")
    return chosen,dict(plan,late=dict(Counter(x.schedule_id for x in chosen if ts.late(plan,x))))
