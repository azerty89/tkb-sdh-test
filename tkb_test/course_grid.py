"""Edit one whole course against a revision-bound snapshot."""
from collections import Counter
from copy import deepcopy
from datetime import date
from hashlib import sha256
import streamlit as st
import trip_solver as ts
from intake import RULES,options,value
from synthetic import SHIFTS

LABEL={"Sáng":"Sáng","Chiều":"Chiều","C1":"Ca 1","C2":"Ca 2","Tối":"Tối"}
SHIFT={v:k for k,v in LABEL.items()}
DAYS=["T2","T3","T4","T5","T6","T7","CN"]

def names(rows,plan):
    return sorted(set(plan.get("roster",[]))|{r.lecturer for r in rows}|
                  {x for course in plan.get("pools",{}).values() for pool in course.values() for x in pool})

def rule(selected):
    return "+".join(k for k,v in RULES.items() if v in selected)

def grid(part,info):
    titles=info.get("titles",{})
    return [{"Bài":x.stt,"Tổ":x.group_label,"Nội dung":titles.get(str(x.stt),x.kind),
        "Ngày":x.session_date,"Ca":LABEL[x.shift],"Giảng viên":x.lecturer,"Phòng":x.room,
        "Loại":x.kind,"Giờ":x.hours} for x in part]

def decode(part,data,roster):
    if len(part)!=len(data):raise ValueError
    result=[]
    for x,d in zip(part,data):
        room=value(d["Phòng"])
        if not room or d["Giảng viên"] not in roster or d["Ca"] not in SHIFT or not isinstance(d["Ngày"],date):raise ValueError
        result.append(x._replace(room=room,lecturer=d["Giảng viên"],shift=SHIFT[d["Ca"]],session_date=d["Ngày"]))
    return result

def review(rows,part,edits,plan,change_rules):
    from term_tools import check
    replacements={ts.key(x):y for x,y in zip(part,edits)}
    after=ts.ordered([replacements.get(ts.key(x),x) for x in rows])
    problems=[]
    diff=[]
    def desc(x):return f"{DAYS[x.session_date.weekday()]} {x.session_date:%d/%m/%Y} · {LABEL[x.shift]} · {x.lecturer} · {x.room}"
    for x,y in zip(part,edits):
        label=f"Bài {x.stt} · Tổ {x.group_label}"
        if x!=y:
            diff.append({"Buổi":label,"Trước":desc(x),"Sau":desc(y)})
            for msg in check(after,y,y,plan):problems.append(label+" · "+msg)
        elif change_rules and y.shift not in ts.slots(plan,y,y.session_date):
            problems.append(label+" · Ca hiện tại nằm ngoài quy tắc mới.")
    return after,diff,problems

def render(head,rows,page):
    from term_tools import publish
    ss=st.session_state
    import planning17 as pl
    plan=pl.init_plan(rows,head.get("plan"))
    import academic_test
    items=academic_test.load()["items"]
    labels={x.schedule_id:f"{x.subject} · {x.cohort} · {x.schedule_id}" for x in rows}
    codes=sorted(labels)
    current=ss.get("_course",codes[0])
    code=st.selectbox("Học phần và lớp",codes,index=codes.index(current) if current in codes else 0,
                      format_func=labels.get,key=f'course_{head["rev"]}')
    ss["_course"]=code
    drafts=ss.setdefault("_drafts",{})
    if drafts and code not in drafts:
        st.warning("Hãy quay lại "+next(iter(drafts))+" để lưu hoặc hoàn tác bản nháp trước khi sửa học phần khác.")
        return
    draft=drafts.get(code,{})
    part=sorted((x for x in rows if x.schedule_id==code),key=lambda x:(x.stt,x.group_label))
    roster=names(rows,plan)
    info=plan.get("courses",{}).get(code,{})
    prefix=f'grid_{head["rev"]}_{code}'
    if ss.get("_editing_course")!=prefix or (info and prefix+str(ss.get(prefix+"_reset",0))+pl.signature([code])+code+"start" not in ss):
        ss["_editing_course"]=prefix
        ss[prefix+"_reset"]=ss.get(prefix+"_reset",0)+1
    version=ss.get(prefix+"_reset",0)
    key=prefix+str(version)
    st.caption(f'Đang sửa #{head["rev"]} · Chỉ điều chỉnh lịch đã duyệt. Phân công kế hoạch nằm ở mục riêng. Lưu trước khi tải lại trang hoặc đổi phiên bản.')
    if info:
        info.setdefault("days",list(range(6 if info.get("sat") else 5)))
        info.setdefault("strict",False)
        info.setdefault("class_cap",5)
        info.setdefault("flex",[])
        if info.get("weekday"):info["weekday"]=rule(options(info["weekday"]))
        if info.get("sat"):info["sat"]=rule(options(info["sat"]))
    original_info=deepcopy(info)
    if info:
        if draft.get("info") and key+"seed" not in ss:info.update(draft["info"])
        if not pl.settings(plan,[code],key,rows):return
    target=plan.pop("_rooms",{}).get(code)
    changed_rules=info!=original_info
    if any(ts.assignment(plan,x) for x in part):
        st.caption("Để áp dụng phân công đã lưu, mở Xếp lại lịch. Buổi đã điểm danh được giữ nguyên.")
    def hm(n):return f"{n//60:02d}:{n%60:02d}"
    st.caption(" · ".join(f"{LABEL[s]} {hm(a)}–{hm(b)}" for s,(a,b) in SHIFTS.items()))
    cfg=ts.limits(plan)
    st.caption(f'Chiều chồng giờ với Ca 1, Ca 2 và Tối. Giới hạn {cfg["cap"]} ca/người/ngày.'+
               (f' Di chuyển mặc định {cfg["minutes"]} phút · {len(cfg["routes"])} tuyến riêng.' if plan else ''))
    st.subheader(f"{len(set(x.stt for x in part))} bài · {len(part)} lượt · {len(roster)} giảng viên trong danh mục")
    st.caption("Bấm đúp vào ngày, ca, giảng viên hoặc phòng để sửa. Có thể đổi nhiều dòng trước khi lưu. Ngày hiển thị theo thứ và ngày/tháng/năm.")
    source=ss.setdefault(key+"seed",draft.get("rows",part))
    if target:source=[x if pl.attendance(items,x) else x._replace(room=target) for x in source]
    edited=st.data_editor(grid(source,info),hide_index=True,width="stretch",height=min(780,40+36*len(part)),
        key=key+"table"+str(ss.get(key+"round",0)),disabled=["Bài","Tổ","Nội dung","Loại","Giờ"],
        column_config={"Ngày":st.column_config.DateColumn(format="ddd DD/MM/YYYY",required=True,min_value=date(1901,1,1),max_value=date(2099,12,31),width=150),
        "Ca":st.column_config.SelectboxColumn(options=list(SHIFT),required=True,width=94),
        "Giảng viên":st.column_config.SelectboxColumn(options=roster,required=True,width=210),
        "Nội dung":st.column_config.TextColumn(width=280),"Phòng":st.column_config.TextColumn(required=True,width=185,max_chars=300)})
    save,undo=st.columns([2,1])
    box=save.empty()
    button="Lưu điều chỉnh lịch"
    box.button(button,disabled=True,key="pending_"+key,help="Sửa bảng và xác nhận các thay đổi để bật nút lưu.")
    if undo.button("Hoàn tác toàn bộ bản nháp"):
        drafts.pop(code,None)
        ss[prefix+"_reset"]=version+1
        st.rerun()
    try:edits=decode(part,edited,roster)
    except ValueError:
        st.error("Kiểm tra ngày, ca, giảng viên và tên phòng hợp lệ.")
        return
    if edits!=part or changed_rules:
        drafts[code]=dict(rows=edits)
        if info:drafts[code]["info"]=deepcopy(info)
        st.warning(f'Chưa lưu · {sum(x!=y for x,y in zip(part,edits))} lượt thay đổi' + (" · Đã đổi quy tắc" if changed_rules else ""))
    else:
        drafts.pop(code,None)
        st.caption("Chưa có thay đổi. Sau khi sửa ô, nhấn Enter hoặc bấm ra ngoài ô.")
    def set_preview(updated):
        ss[key+"seed"]=updated
        ss[key+"round"]=ss.get(key+"round",0)+1
        st.rerun()
    with st.expander("Đổi giảng viên, ngày hoặc ca cho nhiều dòng"):
        selected=st.multiselect("Chọn các lượt cần đổi",list(range(len(edits))),
            format_func=lambda i:f"Bài {edits[i].stt} · {edits[i].group_label} · {edits[i].session_date:%d/%m} · {LABEL[edits[i].shift]}",
            key=key+"pick")
        teacher=st.selectbox("Giảng viên thay thế",roster,index=None,placeholder="Giữ nguyên",key=key+"batch_teacher")
        shift=st.selectbox("Ca thay thế",list(SHIFT),index=None,placeholder="Giữ nguyên",key=key+"batch_shift")
        day=st.date_input("Ngày thay thế",None,format="DD/MM/YYYY",min_value=date(1901,1,1),max_value=date(2099,12,31),key=key+"batch_day")
        if st.button("Cập nhật bảng nháp",disabled=not selected or not (teacher or shift or day)):
            set_preview([x._replace(lecturer=teacher or x.lecturer,shift=SHIFT.get(shift,x.shift),
                         session_date=day or x.session_date) if i in selected else x for i,x in enumerate(edits)])
    extra=[x for x,y in zip(edits,part) if plan and x.lecturer!=y.lecturer and x.lecturer not in ts.pool(plan,y)]
    if extra:
        for x in extra:st.warning(f"Bài {x.stt} · Tổ {x.group_label} · {x.lecturer} ngoài phân công ban đầu.")
        approved=st.checkbox("Đã kiểm tra chuyên môn và đồng ý bổ sung giảng viên cho các bài trên",key=key+sha256(repr(extra).encode()).hexdigest())
        for x in extra:
            if ts.assignment(plan,x):
                st.error("Người dạy nằm ngoài phân công. Cập nhật giảng viên chính hoặc dự phòng trước.")
                return
            pool=plan["pools"][code][str(x.stt)]
            if x.lecturer not in pool:pool.append(x.lecturer)

    if info and st.button("Xếp lại học phần theo ca đã chọn",help="Đặt lại ngày và ca của toàn học phần. Giữ giảng viên, phòng và lịch học phần khác."):
        fixed=[x for x in rows if x.schedule_id!=code]
        keep=set(map(ts.key,fixed))|{ts.key(x) for x in part if pl.attendance(items,x)}
        proposed=ts.seed(fixed+edits,dict(plan,_exams=pl.exam_map(items,rows)),dict(cfg,sub=False),keep)
        if not proposed:st.error("Chưa tìm được phương án. Hãy kiểm tra lại các ca.")
        else:
            by={ts.key(x):x for x in proposed}
            set_preview([by[ts.key(x)] for x in part])
    after,diff,problems=review(rows,part,edits,plan,changed_rules)
    with st.expander("Lịch giảng viên trong toàn kỳ"):
        teacher=st.selectbox("Tra lịch theo tên",roster,index=roster.index(edits[0].lecturer),key=key+"who")
        st.dataframe([{"Ngày":x.session_date,"Ca":LABEL[x.shift],"Môn":x.subject,"Lớp":x.cohort,"Bài":x.stt,"Tổ":x.group_label,"Phòng":x.room} for x in after if x.lecturer==teacher],hide_index=True)
    if not diff and not changed_rules:return
    if extra and not approved:
        problems.append("Cần xác nhận chuyên môn của giảng viên bổ sung trước khi lưu.")
    if changed_rules:st.info("Quy tắc đã thay đổi. Kiểm tra các buổi hiện có trước khi lưu.")
    issue=pl.protect(rows,after,items)
    if issue:problems.append(issue)
    for x in after:
        if x.schedule_id==code and not ts.allowed_load(plan,x,[y for y in after if y.session_date==x.session_date]):
            problems.append(f"Bài {x.stt} vượt giới hạn ca của lớp.")
    if diff:
        st.subheader(f"{len(diff)} lượt thay đổi")
        st.dataframe(diff,hide_index=True,width="stretch")
    if problems:
        st.error("Chưa thể lưu. Kiểm tra các dòng sau.")
        st.text("\n".join(problems))
        return
    if plan:
        if any(x.lecturer!=y.lecturer for x,y in zip(part,edits)):plan["manual_assignment"]=True
        plan["late"]=dict(Counter(x.schedule_id for x in after if ts.late(plan,x)))
        if code in plan["late"]:st.warning(f'{plan["late"][code]} lượt của học phần vượt hạn dự kiến.')
    box.empty()
    with box.container():
        publish(head,after,plan,f"{page} · {code} · {len(diff)} lượt",button)
