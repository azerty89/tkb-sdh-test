"""Session-only preview for the four-sheet TEST import."""
from collections import Counter
from hashlib import sha256
from itertools import combinations
import streamlit as st
import trip_solver as ts
from academic_test import table

def teacher_controls(names,multiple,scope_key):
    selection=[]
    by_place=False
    next_day=True
    if len(names)>1:
        st.markdown("**Thứ tự giảng viên đi dạy**")
        selection=st.multiselect("Chọn lần lượt người đi trước, rồi người tiếp theo",
            sorted(names),key="teachers_"+scope_key,placeholder="Để trống để xếp tự động")
        if selection:
            if multiple:
                by_place=st.radio("Áp dụng thứ tự",["Từng học phần","Gộp các học phần cùng địa phương"],
                                  key="by_place_"+scope_key)== "Gộp các học phần cùng địa phương"
            next_day=st.checkbox("Người tiếp theo bắt đầu từ ngày sau",True,key="next_"+scope_key)
            ordered_names=selection+[n for n in names if n not in selection]
            st.write(" → ".join(f"{i}. {n}" for i,n in enumerate(ordered_names,1)))
            st.caption("Người chưa chọn được xếp cuối theo thứ tự xuất hiện trong lịch. Bỏ tên và chọn lại để đổi vị trí. Xóa hết để trở về tự động.")
            st.caption("Giữ nguyên giảng viên chính và các buổi khóa. Thứ tự áp dụng cho lần tạo phương án này. Ngày nghỉ hoặc lịch bận có thể tạo khoảng trống.")
            selection=ordered_names
    return selection,by_place,next_day


def preview(rows,plan,future=False,upload=False):
    import planning17 as pl
    import academic_test
    from copy import deepcopy
    original_plan=plan
    plan=deepcopy(plan)
    no=(rows,original_plan)
    st.subheader("Xếp lịch và tối ưu chuyến công tác")
    items={} if future or upload else academic_test.load()["items"]
    plan["_exams"]=pl.exam_map(items,rows)
    by={ts.key(x):x for x in rows}
    codes=sorted({x.schedule_id for x in rows})
    def label(k):
        c=plan["courses"][k]
        return f'{k} · {c["subject"]} · {c["cohort"]}'
    if future:
        st.info("Xếp lần đầu toàn bộ kế hoạch trước khi duyệt. Có thể chỉnh quy tắc từng môn.")
    else:
        scope=st.radio("Phạm vi",["Một học phần","Chọn nhiều môn","Theo lớp","Theo địa phương","Toàn kỳ"],horizontal=True)
        if scope=="Một học phần":codes=[pl.pick(rows,"auto")]
        elif scope=="Theo địa phương":
            places=st.multiselect("Địa phương",sorted({ts.city(plan,x) for x in rows}))
            codes=[k for k in codes if plan["courses"][k]["location"] in places]
        elif scope=="Theo lớp":
            classes=st.multiselect("Lớp",sorted({x.cohort for x in rows}))
            codes=[k for k in codes if plan["courses"][k]["cohort"] in classes]
        elif scope=="Chọn nhiều môn":
            codes=st.multiselect("Học phần và lớp",codes,format_func=label,placeholder="Tìm mã hoặc tên học phần")
    if not codes:
        st.info("Chọn phạm vi để xem ngày bắt đầu và ca học.")
        return no
    if not pl.settings(plan,codes,"schedule"+str(future)+str(upload),rows):return no
    sites=sorted({ts.city(plan,x) for x in rows})
    if "" in sites:
        st.warning("Thiếu địa phương. Chọn Toàn kỳ và bổ sung địa điểm từng môn.")
        return no
    def describe(r):
        if r.session_date is None:return f"Chưa xếp · {r.lecturer}"
        return f"{r.session_date:%d/%m/%Y} · {r.shift} · {r.lecturer} · {r.room}"
    protected={k for k,x in by.items() if pl.attendance(items,x)}
    locked={k for k in by if k[0] not in codes}|protected
    if not future:
        locked.update(st.multiselect("Khóa thêm buổi",[k for k in by if k not in locked],
            format_func=lambda k:f"{describe(by[k])} · {label(k[0])} · Bài {k[1]} · {k[2]}",placeholder="Buổi đã điểm danh tự động khóa"))
    st.caption(f"{len(rows)-len(locked)} lượt có thể xếp · {len(locked)} giữ nguyên · {len(protected)} đã điểm danh. Đối chiếu toàn kỳ.")
    goal=st.radio("Ưu tiên",["Dạy liên tục","Tiến độ","Gom chuyến","Ngày người","Cân bằng"],index=0,horizontal=True)
    continuous=goal=="Dạy liên tục"
    if continuous:
        st.caption("Ưu tiên đúng hạn, sau đó giảm lượt quay lại trong mỗi mã lịch (A → B → A) và dồn các ngày dạy tại cùng địa phương.")
        if st.checkbox("Cho phép đảo thứ tự tất cả bài trong phạm vi đã chọn",True,
                       key="flex_all_"+pl.signature(sorted(codes)),
                       help="Tắt nếu có bài yêu cầu học trước. Khi duyệt, quy tắc này được lưu cùng lịch. Buổi khóa vẫn giữ nguyên."):
            st.caption("Khi duyệt, quy tắc đảo thứ tự bài sẽ được lưu cho các mã đã chọn. Tắt tùy chọn trên nếu cần giữ thứ tự bài.")
            for code in codes:
                plan["courses"][code]["flex"]=sorted({x.stt for x in rows if x.schedule_id==code})
        else:
            st.caption("Chỉ đảo những bài đã cho phép trong Phòng và thứ tự bài. Thứ tự cố định có thể khiến giảng viên phải quay lại.")
    base=pl.prepare(rows,plan,locked)
    names=list(dict.fromkeys(x.lecturer for x in ts.ordered(base) if x.schedule_id in codes))
    selection,by_place,next_day=teacher_controls(names if continuous else [],len(codes)>1,
        pl.signature([sorted(codes),sorted(names),future,upload]))
    if selection:
        fresh=True
        sub=False
    else:
        fresh=future or st.checkbox("Xếp lại từ ngày bắt đầu",help="Bỏ mốc cũ của các buổi được phép xếp lại.")
        sub=st.checkbox("Cho phép đổi sang giảng viên dự phòng đã phân công",False)
    if any(not plan["courses"][k]["weekday"] and not plan["courses"][k]["sat"] for k in codes):
        st.error("Còn môn chưa có ca học. Chọn chỉnh riêng hoặc áp dụng chung.")
        return no
    prev=plan.get("trip_options",{})
    saved_limits=ts.limits(plan)
    with st.expander("Thời gian đi đường, giới hạn và chi phí"):
        home=st.selectbox("Nơi xuất phát",sorted(set(sites+["Hà Nội"])),index=sorted(set(sites+["Hà Nội"])).index(prev["home"] if prev.get("home") in sites else "Hà Nội"))
        cap=st.number_input("Tối đa số ca mỗi người mỗi ngày",1,5,saved_limits["cap"])
        span=st.number_input("Số ngày tối đa để tính chung một chuyến",1,30,prev.get("span",5))
        wait=st.number_input("Số ngày trống được nối giữa hai ngày dạy",0,7,prev.get("wait",0))
        minutes=st.number_input("Số phút tối thiểu giữa hai nơi dạy khác nhau",0,2880,saved_limits["minutes"])
        routes={}
        if st.checkbox("Đặt thời gian theo tuyến hai chiều",bool(saved_limits["routes"])):
            for a,b in combinations(sites,2):
                routes[a,b]=st.number_input(f"{a} ↔ {b} (phút)",0,2880,saved_limits["routes"].get((a,b),minutes))
        fare=st.number_input("Chi phí mỗi chuyến (đ)",0,100000000,prev.get("fare",0))
        perday=st.number_input("Phụ cấp mỗi ngày đi tỉnh (đ)",0,100000000,prev.get("perday",0))
    cfg=dict(continuous=continuous,fresh=fresh,home=home,cap=cap,span=span,wait=wait,minutes=minutes,routes=routes,fare=fare,perday=perday,sub=sub)
    if selection:
        cfg.update(teacher_order=selection,order_codes=sorted(codes),by_place=by_place,next_day=next_day)
    st.caption(f"Tối đa {cap} ca/ngày · mặc định {minutes} phút đổi địa phương · gom tối đa {span} ngày/chuyến. Ngày công tác ước tính từ ngày dạy đầu đến cuối, chưa tính hành trình đi và về. Mỗi lượt theo tổ chiếm một ca. Hãy kiểm tra ghi chú tự do trong Excel.")
    token=sha256(repr((rows,base,plan,goal,cfg,sorted(locked),sorted(codes))).encode()).hexdigest()
    if st.button("Tạo phương án",disabled=len(locked)==len(rows),type="primary"):
        st.session_state.pop("pick_"+token,None)
        with st.spinner("Đang kiểm tra ca, phòng, lớp, lịch bận và ghép chuyến…"):
            try:st.session_state.travel_result=(token,ts.solve(base,plan,cfg,locked))
            except ts.OrderConflict as exc:
                st.session_state.pop("travel_result",None)
                st.error(str(exc))
                st.caption("Lịch chung vẫn giữ nguyên. Có thể đổi thứ tự hoặc cho phép chuyển người trong cùng ngày.")
                return no
            except ImportError:
                st.error("Máy chủ chưa tải được OR-Tools. Lịch chung được giữ nguyên.")
                return no
    saved,result=st.session_state.get("travel_result",(None,None))
    if token!=saved:
        if saved:st.caption("Điều kiện đã đổi. Bấm Tạo phương án để tính lại.")
        return no
    if not result:
        st.warning("Chưa xếp được theo điều kiện đã chọn. Kiểm tra hạn, ca, buổi khóa và lịch thi.")
        issues=ts.validate(base,plan,cfg,base,locked,True)
        for reason,n in issues.items():st.write(f"{reason} · {n}")
        for k in codes:
            c=plan["courses"][k]
            if c.get("strict"):st.caption(f'{k} · Hạn bắt buộc {c["end"]}. Có thể mở thêm ca hoặc điều chỉnh hạn.')
        
        return no
    original="Giữ lịch đầu vào"
    choices=result
    errors={k:ts.validate(v,plan,cfg,base,locked) for k,v in choices.items()}
    def subset(v):
        return ts.ordered([x for x in v if x.schedule_id in codes])
    stats={k:ts.metrics(subset(v),plan,cfg) for k,v in choices.items()}
    stats[original]=ts.metrics(subset(rows),plan,cfg) if not future else Counter()
    def rank(k):
        m=stats[k]
        if continuous:
            return (m["Vượt hạn"],m["Lượt quay lại"],m["Đợt dạy tách thêm"],m["Chuyến"],
                    m["Ngày người đi tỉnh"],len(set(choices[k])-set(rows)),not k.startswith(goal))
        return (*pl.ranking(m,goal),not k.startswith(goal),len(set(choices[k])-set(rows)))
    best=min(result,key=rank)
    st.subheader("Kết quả xếp lịch")
    controls=st.container()
    with controls.expander("So sánh và chọn phương án khác"):
        name=st.radio("Lịch hiển thị",[best]+[k for k in choices if k!=best],key="pick_"+token)
        table([{"Phương án":k,**stats[k],"Vi phạm toàn kỳ":sum(errors[k].values())}
               for k in choices],"So_sanh_chuyen")
    chosen=choices[name]
    part=subset(chosen)
    if selection:
        st.markdown("**Thứ tự và ngày đi dạy dự kiến**")
        for scope,blocks in ts.teaching_blocks(part,plan,cfg):
            st.text(scope)
            for i,(teacher,lessons) in enumerate(blocks,1):
                dates=sorted({x.session_date for x in lessons})
                st.write(f"{i}. {teacher} · {len(lessons)} buổi · "+", ".join(d.strftime("%d/%m/%Y") for d in dates))
    changed=[x for x in part if x!=by[ts.key(x)]]
    st.caption(f"{name} · Bản xem trước chưa lưu · {len(codes)} học phần/lớp · {len(part)} lượt · {len(changed)} lượt đổi")
    cols=st.columns(3)
    for col,k in zip(cols,["Chuyến","Ngày người đi tỉnh","Chuyến nhiều môn"]):
        col.metric(k,f"{stats[original][k]} → {stats[name][k]}")
    if continuous:
        counts=stats[name]
        for metric in ("Lượt quay lại","Đợt dạy tách thêm"):
            before="" if future else str(stats[original][metric])+" → "
            st.write(f"{metric} · {before}{counts[metric]}")
        st.caption("Mỗi lần dạy lại sau người khác trong cùng mã lịch tính một lượt quay lại. Mỗi khoảng nghỉ ít nhất một ngày tại cùng địa phương tính một lần tách đợt, kể cả cuối tuần.")
        if counts["Lượt quay lại"] or counts["Đợt dạy tách thêm"]:
            st.warning("Còn lịch bị tách đợt. Kiểm tra thứ tự bài, ca học, buổi khóa và lịch bận trước khi duyệt.")
    nteacher=sum(x.lecturer!=by[ts.key(x)].lecturer for x in part)
    st.write(f"{nteacher} lượt đổi người dạy · {stats[name]['Vượt hạn']} lượt vượt hạn trong phạm vi")
    if not changed:
        st.info("Lịch trùng đầu vào. Không tìm thấy thay đổi tốt hơn trong các phương án đã thử.")
    if stats[name]["Vượt hạn"]:
        st.warning(f'{stats[name]["Vượt hạn"]} lượt vượt hạn kết thúc.')
    tt=ts.trips(part,plan,cfg)
    mixed=[t for t in tt if len(t["codes"])>1]
    if mixed:
        with st.expander(f"{len(mixed)} chuyến ghép nhiều học phần",expanded=len(mixed)<=2):
            for t in mixed:
                st.write(f'{t["teacher"]} · {t["site"]} · {t["first"]:%d/%m/%Y} – {t["last"]:%d/%m/%Y} · '+ " + ".join(sorted(t["codes"])))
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
    if st.checkbox("Chuẩn bị Word nháp theo phạm vi đã chọn",key="doc"+token):
        from hup_form import form_bytes
        st.download_button("Tải Word nháp",form_bytes(part,plan,"BẢN NHÁP · CHƯA DUYỆT"),"TKB_NHAP.docx",on_click="ignore")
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
    if stats[name]["Vượt hạn"] and not st.checkbox("Đã kiểm tra các lượt vượt hạn dự kiến",key="late"+token+name):
        return no
    plan.pop("_exams",None)
    plan["trip_options"]=dict(home=home,span=span,wait=wait,fare=fare,perday=perday)
    if nteacher and not st.checkbox("Đã rà soát các lượt đổi người dạy",key="teacher"+token+name):return no
    if not changed and plan.get("courses")==original_plan.get("courses") and plan.get("trip_options")==original_plan.get("trip_options") and ts.limits(plan)==ts.limits({"travel_limits":ts.save_limits(cfg)}):return no
    return chosen,dict(plan,travel_limits=ts.save_limits(cfg),late=dict(Counter(x.schedule_id for x in chosen if ts.late(plan,x))))
