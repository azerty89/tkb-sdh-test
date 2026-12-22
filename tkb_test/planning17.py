"""Separate lesson-level assignments from the timetable released to viewers."""
from collections import Counter
from copy import deepcopy
from datetime import date
from hashlib import sha256
from io import BytesIO
import json
import streamlit as st
import trip_solver as ts
from course_grid import LABEL,DAYS,names,rule
from intake import options
from synthetic import Row,SHIFTS

PLAN="Kế hoạch đào tạo"
CAT="Danh mục"
TRAVEL="Công tác giảng viên"
HISTORY="Phiên bản và nhật ký"
ASSIGN="Phân công giảng dạy"
AUTO="Xếp lại lịch"

def signature(obj):
    return sha256(json.dumps(obj,default=str,sort_keys=True,ensure_ascii=False).encode()).hexdigest()[:18]

def init_plan(rows,plan):
    if plan:return deepcopy(plan)
    groups={}
    for x in rows:groups.setdefault(x.schedule_id,[]).append(x)
    courses={}
    for k,g in groups.items():
        courses[k]=dict(subject=g[0].subject,cohort=g[0].cohort,location="",titles={},
            start=min(x.session_date for x in g).isoformat(),end=max(x.session_date for x in g).isoformat(),
            weekday=rule(set(x.shift for x in g)),sat=rule(set(x.shift for x in g if x.session_date.weekday()==5)),
            reason="",source="",size=0)
    return dict(courses=courses,pools={k:{str(x.stt):sorted({z.lecturer for z in g if z.stt==x.stt}) for x in g} for k,g in groups.items()},
        blocked=[],roster=names(rows,{}),late={},teachers=len(names(rows,{})),blocks=0,original=len(rows),inherited=0,lessons=len(rows),single=True)

def pick(rows,prefix):
    labels={x.schedule_id:f"{x.subject} · {x.cohort} · {x.schedule_id}" for x in rows}
    keys=sorted(labels)
    current=st.session_state.get("_course")
    k=st.selectbox("Học phần và lớp",keys,index=keys.index(current) if current in keys else 0,format_func=labels.get,key=prefix+"code")
    st.session_state["_course"]=k
    return k

def workspace(head,rows):
    plan=init_plan(rows,head.get("plan"))
    staged=plan.get("staged")
    if staged:
        dest=st.radio("Bộ dữ liệu",["Lịch đã duyệt","Kế hoạch chưa xếp"],index=int(st.session_state.get("_future",False)),horizontal=True)
        st.session_state["_future"]=dest=="Kế hoạch chưa xếp"
        if st.session_state["_future"]:
            st.info("Đang chuẩn bị kế hoạch mới · Chưa tác động lịch giảng, hồ sơ hoặc báo cáo.")
            return [Row(*x) for x in staged["lessons"]],staged["plan"],True
    return rows,plan,False

def store_plan(head,rows,plan,future,title,button):
    from term_tools import publish
    if future:
        parent=deepcopy(head["plan"])
        parent["staged"]["plan"]=plan
        plan=parent
    publish(head,rows,plan,title,button,planning=True)

def training(head,rows):
    import terms
    st.title(PLAN)
    st.caption("Bước 1 · Nhập bài giảng và tổ. Bước 2 · Phân công. Bước 3 · Xếp và duyệt lịch.")
    master=init_plan(rows,head.get("plan"))
    if master.get("staged"):
        st.warning("Có kế hoạch đã lưu chưa xếp. Mở Phân công giảng dạy và chọn Kế hoạch chưa xếp.")
    up=st.file_uploader("Nhập kế hoạch Excel 4 sheet · Chưa xếp ngày và ca",type=["xlsx"],max_upload_size=2)
    if up:
        try:
            rr,pp=terms.inspect_excel(up.getvalue(),prepare=True)
            if not pp:raise ValueError
        except Exception:
            st.error("Cần đúng mẫu 4 sheet, đủ bài, tổ và giảng viên. Lịch đã lưu giữ nguyên.")
            return
        terms.plan_summary(pp)
        st.write(f"{len(rr)} lượt theo tổ · Chưa gán ngày hoặc ca.")
        if master.get("staged") and not st.checkbox("Thay kế hoạch đang chuẩn bị"):return
        master["staged"]=dict(lessons=[list(x) for x in rr],plan=pp)
        store_plan(head,rows,master,False,"Kế hoạch đầu kỳ · Chưa xếp","Lưu kế hoạch chưa xếp")
    elif not master.get("single"):
        terms.plan_summary(master)
    st.caption("Tệp có lịch sẵn hoặc khôi phục lịch cũ nằm trong Thay lịch & khôi phục.")

def assign_default(p,x):
    return ts.assignment(p,x) or dict(main=x.lecturer,others=[n for n in ts.pool(p,x) if n!=x.lecturer],locked=False)

def assign_row(x,p):
    a=assign_default(p,x)
    return {"Bài":x.stt,"Tổ":x.group_label,"Nội dung":p["courses"][x.schedule_id].get("titles",{}).get(str(x.stt),x.kind),
        "Loại":x.kind,"Giờ":x.hours,"Giảng viên chính":a["main"],"Dự phòng":a["others"],"Khóa":a["locked"]}

def assignments(head,rows):
    st.title(ASSIGN)
    work,p,future=workspace(head,rows)
    prefix=f'as{head["rev"]}_{int(future)}_'
    code=pick(work,prefix)
    part=sorted([x for x in work if x.schedule_id==code],key=ts.key)
    roster=names(work,p)
    ss=st.session_state
    key=prefix+code
    drafts=ss.setdefault("_asdraft",{})
    if drafts and key not in drafts:
        st.warning("Còn bản nháp tại "+next(iter(drafts.values()))["code"]+". Hãy quay lại lưu hoặc bỏ nháp.")
        return
    original=[assign_row(x,p) for x in part]
    def replace(data):
        ss[key+"seed"]=data
        ss[key+"v"]=ss.get(key+"v",0)+1
        st.rerun()
    if key in drafts and key+"editor"+str(ss.get(key+"v",0)) not in ss:
        ss[key+"seed"]=drafts[key]["data"]
    st.caption(f"{len(part)} lượt theo tổ · Chọn người theo bài. Khóa để giữ người ngay cả khi cho phép thay thế.")
    table=st.data_editor(ss.get(key+"seed",original),hide_index=True,width="stretch",height=min(750,45+35*len(part)),
        key=key+"editor"+str(ss.get(key+"v",0)),disabled=["Bài","Tổ","Nội dung","Loại","Giờ"],
        column_config={"Giảng viên chính":st.column_config.SelectboxColumn(options=roster,required=True,width=205),
        "Dự phòng":st.column_config.MultiselectColumn(options=roster,width=200),"Khóa":st.column_config.CheckboxColumn(),
        "Nội dung":st.column_config.TextColumn(width=240)})
    with st.expander("Phân công nhiều bài hoặc sao chép từ lớp khác"):
        selected=st.multiselect("Bài và tổ",range(len(part)),format_func=lambda i:f"Bài {part[i].stt} · Tổ {part[i].group_label}",key=key+"many")
        person=st.selectbox("Giảng viên chính",roster,index=None,key=key+"teacher")
        if st.button("Gán cho các dòng đã chọn",disabled=not selected or not person):
            new=deepcopy(table)
            for i in selected:
                new[i]["Giảng viên chính"]=person
                new[i]["Dự phòng"]=[n for n in new[i]["Dự phòng"] if n!=person]
            replace(new)
        eligible=sorted({x.schedule_id for x in work if x.schedule_id!=code and x.subject==part[0].subject})
        other=st.selectbox("Lớp cùng học phần",eligible,index=None,key=key+"copy")
        if st.button("Sao chép theo bài và tổ",disabled=not other):
            source={(x.stt,x.group_label,x.kind,x.hours):assign_row(x,p) for x in work if x.schedule_id==other}
            new=deepcopy(table)
            for i,x in enumerate(part):
                src=source.get((x.stt,x.group_label,x.kind,x.hours))
                if src and src["Nội dung"]==new[i]["Nội dung"]:
                    for field in ("Giảng viên chính","Dự phòng","Khóa"):new[i][field]=src[field]
            if new==table:st.info("Không có dòng tương ứng cần thay đổi.")
            else:replace(new)
    changed=sum(a!=b for a,b in zip(table,original))
    if changed:drafts[key]=dict(code=code,data=table)
    else:drafts.pop(key,None)
    if st.button("Bỏ bản nháp phân công",disabled=not changed):
        drafts.pop(key,None)
        replace(original)
    total=Counter()
    extra=set()
    for x,d in zip(part,table):
        main=d["Giảng viên chính"]
        alt=d["Dự phòng"] or []
        if not main or main in alt or not {main,*alt}<=set(roster):
            st.error(f"Bài {x.stt} · Chọn người chính và dự phòng khác nhau trong danh mục.")
            return
        extra.update({main,*alt}-set(p["pools"][code][str(x.stt)])-{x.lecturer})
        p.setdefault("assignments",{}).setdefault(code,{})[ts.ident(x)]=dict(main=main,others=alt,locked=bool(d["Khóa"]))
        total[main]+=x.hours
    with st.expander("Tổng giờ phân công của tất cả học phần"):
        full=Counter()
        for x in work:full[assign_default(p,x)["main"]]+=x.hours
        st.dataframe([{"Giảng viên":n,"Giờ toàn kỳ":v} for n,v in sorted(full.items())],hide_index=True)
    st.write("Giờ phân công trong học phần")
    st.dataframe([{"Giảng viên":k,"Giờ":v} for k,v in total.items()],hide_index=True)
    if not changed:
        st.button("Lưu phân công",disabled=True)
        return
    st.warning(f"{changed} lượt thay đổi · Chỉ lưu phân công. Lịch giảng tiếp tục dùng người đã duyệt.")
    if extra and not st.checkbox("Đã kiểm tra chuyên môn của "+", ".join(sorted(extra)),key=signature(table)):return
    store_plan(head,rows,p,future,"Phân công · "+code,"Lưu phân công")

def hm(v):return f"{v//60:02d}:{v%60:02d}"
def shift(s):return f"{LABEL[s]} · {hm(SHIFTS[s][0])}–{hm(SHIFTS[s][1])}"

def settings(p,codes,key,rows):
    if not codes:return False
    st.subheader("Ngày và ca học")
    st.caption("Ngày bắt đầu là ngày sớm nhất. Ca Chiều chồng giờ với Ca 1, Ca 2 và Tối. Chủ nhật nghỉ.")
    def form(info,k):
        a,b=st.columns(2)
        start=a.date_input("Bắt đầu từ",date.fromisoformat(info["start"]),format="DD/MM/YYYY",key=k+"start")
        end=b.date_input("Hạn kết thúc",date.fromisoformat(info["end"]),format="DD/MM/YYYY",key=k+"end")
        days=st.multiselect("Ngày trong tuần",DAYS[:5],[DAYS[i] for i in info.get("days",range(5)) if i<5],key=k+"days")
        presets={"Theo học phần":None,"Sáng + Chiều":["Sáng","Chiều"],"Sáng + C1 + C2":["Sáng","C1","C2"],"C1 + C2":["C1","C2"],"Chỉ tối":["Tối"]}
        shortcut=st.selectbox("Chọn nhanh ca",list(presets),key=k+"preset")
        wd=st.multiselect("Ca ngày thường",list(LABEL),presets[shortcut] or (options(info["weekday"]) if info["weekday"] else []),format_func=shift,key=k+"wd"+shortcut)
        sat=st.toggle("Học thứ Bảy",bool(info["sat"]),key=k+"sat")
        sa=st.multiselect("Ca thứ Bảy",list(LABEL),options(info["sat"]) if info["sat"] else wd,format_func=shift,key=k+"sa") if sat else []
        strict=st.checkbox("Bắt buộc đúng hạn",info.get("strict",True),key=k+"strict")
        cap=st.number_input("Số ca tối đa mỗi ngày của lớp",1,5,info.get("class_cap",5),key=k+"class")
        if not start or not end or start>end or (days and not wd) or (sat and not sa) or not (days or sat):
            st.error("Kiểm tra khoảng ngày và chọn ít nhất một ca cho mỗi nhóm ngày học.")
            return None
        return dict(start=start.isoformat(),end=end.isoformat(),days=[DAYS.index(d) for d in days]+([5] if sat else []),
            weekday=rule(wd),sat=rule(sa),strict=strict,class_cap=cap)
    key+=signature(sorted(codes))
    common=len(codes)>1 and st.toggle("Áp dụng chung ngày và ca cho các môn đã chọn",False,key=key+"common")
    changes={}
    if len(codes)>3 and not common:
        st.dataframe([{"Mã":c,"Bắt đầu":p["courses"][c]["start"],"Hạn":p["courses"][c]["end"],
            "Ca":p["courses"][c]["weekday"],"Thứ Bảy":p["courses"][c]["sat"] or "Nghỉ"} for c in codes],hide_index=True)
        codes=st.multiselect("Chỉnh riêng các môn · Bỏ trống để giữ quy tắc hiện có",codes,key=key+"custom")
    if common:
        st.caption("Khởi tạo theo môn đầu tiên. Kiểm tra trước khi áp dụng cho cả nhóm.")
        values=form(p["courses"][codes[0]],key+"all")
        if not values:return False
    valid=True
    if common and len(codes)>3:
        for c in codes:p["courses"][c].update(values)
        codes=st.multiselect("Tùy chỉnh địa điểm và thứ tự bài",codes,key=key+"extra")
    for code in codes:
        info=p["courses"][code]
        k=key+code
        with st.expander(code+" · "+info["subject"],expanded=len(codes)<=2):
            data=values if common else form(info,k)
            if not data:
                valid=False
                continue
            info.update(data)
            info["location"]=st.text_input("Địa phương",info.get("location",""),key=k+"city",max_chars=100).strip()
            if not info["location"]:
                st.error("Thiếu địa phương.")
                valid=False
            with st.expander("Phòng và thứ tự bài"):
                room=st.selectbox("Phòng cho các buổi chưa khóa",["Giữ từng phòng"]+sorted({x.room for x in rows}),key=k+"room")
                if room!="Giữ từng phòng":changes[code]=room
                nums=sorted({x.stt for x in rows if x.schedule_id==code})
                info["flex"]=st.multiselect("Bài được phép đảo thứ tự",nums,info.get("flex",[]),key=k+"flex")
    p["_rooms"]=changes
    return valid

def exam_map(items,rows):
    classes={x.schedule_id:x.cohort for x in rows}
    return {k:dict(v["exam"],cohort=classes[k]) for k,v in items.items() if k in classes and v.get("exam")}

def attendance(items,x):
    return ts.ident(x) in items.get(x.schedule_id,{}).get("attendance",{})

def protect(original,new,items):
    from intake import overlaps
    before={ts.key(x):x for x in original}
    exams=exam_map(items,new)
    for x in new:
        if x==before.get(ts.key(x)):continue
        if attendance(items,x):return f"{x.schedule_id} · Bài {x.stt} đã điểm danh."
        d=x.session_date.isoformat()
        for code,e in exams.items():
            if (x.schedule_id==code and d>=e["day"]) or (d==e["day"] and overlaps(x.shift,e["shift"]) and
                (x.room==e["room"] or x.lecturer==e["watch"] or x.cohort==e["cohort"])):
                return f"{x.schedule_id} · Bài {x.stt} xung đột kỳ thi {code}."
    return ""

def prepare(rows,p,locked):
    out=[]
    rooms=p.pop("_rooms",{})
    for x in rows:
        if ts.key(x) not in locked:
            x=x._replace(lecturer=assign_default(p,x)["main"],room=rooms.get(x.schedule_id,x.room))
        if x.session_date is None:
            x=x._replace(session_date=date.fromisoformat(p["courses"][x.schedule_id]["start"]),shift="Sáng")
        out.append(x)
    return out

def ranking(m,goal):
    a,b,c=m["Vượt hạn"],m["Chuyến"],m["Ngày người đi tỉnh"]
    return {"Tiến độ":(a,c,b),"Gom chuyến":(b,c,a),"Ngày người":(c,b,a),"Cân bằng":(a*10+b*3+c,a,b)}[goal]

def overview(head,rows,page):
    p=init_plan(rows,head.get("plan"))
    st.title(page)
    if page==CAT:
        kind=st.radio("Danh mục",["Học phần","Giảng viên","Lớp","Phòng","Địa phương"],horizontal=True)
        if kind=="Học phần":
            st.dataframe([{"Mã":k,"Tên":v["subject"],"Lớp":v["cohort"],"Tín chỉ":v.get("credits"),"Chờ bổ sung":v.get("reason","")} for k,v in p["courses"].items()],hide_index=True)
        else:
            values={"Giảng viên":names(rows,p),"Lớp":{x.cohort for x in rows},"Phòng":{x.room for x in rows},"Địa phương":{ts.city(p,x) for x in rows}}[kind]
            st.dataframe([{kind:v} for v in sorted(values)],hide_index=True)
    elif page==HISTORY:
        from terms import call
        st.caption("Khôi phục tại Thay lịch & khôi phục. Mỗi lần lưu tạo phiên bản mới.")
        st.dataframe([{"Bản":x["rev"],"Nguồn":x["origin"],"Tên":x["label"],"Người lưu":x["editor"],"Thời điểm":x["stamp"]} for x in call("term_list")["items"]],hide_index=True)
    else:
        from academic_test import table
        c=dict(home="Hà Nội",span=5,wait=0,fare=0,perday=0)
        c.update(p.get("trip_options",{}))
        person=st.selectbox("Giảng viên",["Tất cả"]+sorted({x.lecturer for x in rows}))
        part=rows if person=="Tất cả" else [x for x in rows if x.lecturer==person]
        trips=ts.trips(part,p,c)
        st.write(f'{len(trips)} chuyến · {sum(t["duration"] for t in trips)} ngày người · Nơi xuất phát {c["home"]}')
        if trips:table([{"Giảng viên":t["teacher"],"Nơi dạy":t["site"],"Từ":t["first"],"Đến":t["last"],"Số ngày":t["duration"],"Mã":" / ".join(sorted(t["codes"])),"Dự toán":c["fare"]+t["duration"]*c["perday"]} for t in trips],"Cong_tac")
