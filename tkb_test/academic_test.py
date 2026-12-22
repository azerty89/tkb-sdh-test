"""TEST academic workflows. No addresses, uploads, or transport."""
from collections import defaultdict
from datetime import date,timedelta
from copy import deepcopy
import csv,io
import streamlit as st
from synthetic import SHIFTS
import shared_schedule as db
import office_test_ui as office

PAGES=["Điều hành giáo vụ","Lớp và điểm danh","Thi và trả điểm","Khối lượng giảng dạy","Lịch sử hồ sơ"]
STAGES=["Lên lịch","Đã thi","Đã chấm","Đã trả điểm"]

def load():
    if db.use_bridge():
        return db.signed_calendar(history="operations")
    return st.session_state.setdefault("academic",dict(rev=0,items={}))

def save(rec,items,editor):
    if st.session_state.role!="Giáo vụ" or not editor.strip():
        raise ValueError
    if items==rec["items"]:
        st.info("Chưa có thay đổi.")
        return
    if db.use_bridge():
        result=db.signed_calendar(history=dict(op="save_ops",rev=rec["rev"],items=items,editor=editor))
        if result["rev"]!=rec["rev"]+1:
            raise ValueError
    else:
        rec.update(items=items,rev=rec["rev"]+1)
    st.session_state.ops_ok=True
    st.rerun()

def students(code,size):
    return [f"{code} · Học viên {i:02}" for i in range(1,size+1)]

def overlap(a,b):
    return max(SHIFTS[a][0],SHIFTS[b][0])<min(SHIFTS[a][1],SHIFTS[b][1])

def clash(rows,items,code,exam):
    cohort=next(r.cohort for r in rows if r.schedule_id==code)
    for r in rows:
        if r.session_date.isoformat()==exam["day"] and overlap(r.shift,exam["shift"]):
            if r.room==exam["room"] or r.lecturer==exam["watch"] or r.cohort==cohort:
                return r.schedule_id
    classes={r.schedule_id:r.cohort for r in rows}
    for k,v in items.items():
        e=v.get("exam")
        if k!=code and e and e["day"]==exam["day"] and overlap(e["shift"],exam["shift"]):
            if e["room"]==exam["room"] or e["watch"]==exam["watch"] or classes[k]==cohort:
                return k

def workload(rows):
    stats=defaultdict(list)
    for r in rows:
        stats[r.lecturer].append(r)
    return [{"Giảng viên":name,"Lịch":len({r.schedule_id for r in part}),
             "Buổi theo tổ":len(part),"Giờ theo tổ":sum(r.hours for r in part),
             **{kind:sum(r.hours for r in part if r.kind==kind) for kind in ("LT","TH","Seminar")}}
            for name,part in sorted(stats.items())]

def table(records,name):
    if not records:
        st.info("Không có dòng phù hợp.")
        return
    st.dataframe(records,hide_index=True,width="stretch")
    buf=io.StringIO()
    writer=csv.DictWriter(buf,fieldnames=records[0])
    writer.writeheader()
    for r in records:
        writer.writerow({k:"'"+v if isinstance(v,str) and v.lstrip().startswith(("=","+","-","@")) else v for k,v in r.items()})
    st.download_button("Tải CSV · "+name,buf.getvalue().encode("utf-8-sig"),name+"_TEST.csv","text/csv")

def progress(rows,files,labels,items,today):
    result=[]
    for k,rec in sorted(files.items()):
        docs=rec["items"]
        group=[r for r in rows if r.schedule_id==k]
        data=items.get(k,{})
        exam=data.get("exam",{})
        result.append({"Học phần":labels[k],"Đã qua / tổng buổi":f"{sum(r.session_date<today for r in group)} / {len(group)}",
        "Đã duyệt / 5":sum(x["state"]=="accepted" for x in docs.values()),
        "Quá hạn":len(office.pending(docs,today)),"Đã điểm danh":len(data.get("attendance",{})),
        "Thi":exam.get("stage","Chưa xếp"),"Ngày thi":exam.get("day",""),
        "Cảnh báo":"Trùng lịch" if exam and clash(rows,items,k,exam) else
        "Chưa ghi nhận thi" if exam and exam["day"]<today.isoformat() and exam["stage"]==STAGES[0] else ""})
    return sorted(result,key=lambda x:(bool(x["Cảnh báo"]),x["Quá hạn"]),reverse=True)

def render(page,rows,labels,today,files,base):
    ss=st.session_state
    st.title(page)
    st.caption("TEST · Học viên giả lập theo học phần · Không gửi email")
    codes=getattr(base,"codes",{})
    coded=[r._replace(room=codes.get(r.room,r.room),lecturer=codes.get(r.lecturer,r.lecturer)) for r in rows]
    if page==PAGES[3]:
        classes=st.multiselect("Lọc lớp",sorted({r.cohort for r in rows}))
        period=st.date_input("Khoảng báo cáo",(min(r.session_date for r in rows),max(r.session_date for r in rows)),format="DD/MM/YYYY")
        if len(period)!=2:return
        part=[r for r in rows if period[0]<=r.session_date<=period[1] and (not classes or r.cohort in classes)]
        st.metric("Giờ theo tổ",f"{sum(r.hours for r in part):g}")
        st.caption("Cộng từng dòng phân công, kể cả các tổ song song. Chưa áp dụng hệ số thanh toán.")
        table(workload(part),"gio_giang")
        return
    if page==PAGES[4]:
        if not db.use_bridge():
            st.info("Nhật ký tập trung chỉ có trên Supabase TEST.")
            return
        log=db.signed_calendar(history="ops_log")["log"]
        st.caption("15 lần cập nhật gần nhất · Giờ Việt Nam")
        if not log:st.info("Chưa có cập nhật.")
        for x in log:
            with st.expander(f'{x["stamp"]} · {x["editor"]} · {labels.get(x["scope"],"Lớp và thi")}'):
                for k in sorted(x["prior"].keys()|x["latest"].keys()):
                    a,b=x["prior"].get(k),x["latest"].get(k)
                    if a!=b:
                        st.write(labels.get(k,office.DOCS.get(k,k)))
                        st.json({"Trước":a,"Sau":b})
        return
    rec=load()
    rev=rec["rev"]
    items=deepcopy(rec["items"])
    if ss.pop("ops_ok",False):st.success("Đã lưu thay đổi.")
    elif ss.get("ops_rev",rev)!=rev:st.warning("Dữ liệu đã đổi ở phiên khác. Hãy đối chiếu bản mới trước khi sửa.")
    ss.ops_rev=rev
    if page==PAGES[0]:
        day=st.date_input("Ngày đối chiếu",today,format="DD/MM/YYYY")
        if not day:return
        report=progress(coded,files,labels,items,day)
        a,b,c=st.columns(3)
        a.metric("Buổi trong 7 ngày",sum(0<=(r.session_date-day).days<7 for r in rows))
        b.metric("Tài liệu quá hạn",sum(x["Quá hạn"] for x in report))
        c.metric("Đã trả điểm",sum(x["Thi"]==STAGES[-1] for x in report))
        if st.checkbox("Chỉ hiện học phần cần xử lý"):
            report=[x for x in report if x["Quá hạn"] or x["Cảnh báo"]]
        table(report,"tien_do")
        return
    codes_list=sorted(labels)
    active=ss.get("_course")
    code=st.selectbox("Học phần và lớp",codes_list,index=codes_list.index(active) if active in labels else 0,format_func=lambda k:labels[k]+" · "+k)
    ss["_course"]=code
    group=[r for r in rows if r.schedule_id==code]
    data=items.setdefault(code,{})
    size=data.get("size",12)
    key=f"{page}_{code}_{rev}"
    who=ss.get("staff_id") or st.text_input("Tên người cập nhật (tự khai)",max_chars=55).strip()
    def commit():
        if not who:st.warning("Cần tên người cập nhật.")
        else:save(rec,items,who if ss.get("staff_id") else "Tự khai · "+who)
    if page==PAGES[1]:
        attendance=data.get("attendance",{})
        size=st.number_input("Sĩ số giả lập",1,60,size,key=key,disabled=bool(attendance or data.get("exam")))
        data["size"]=size
        names=students(code,size)
        st.caption("Sĩ số khóa sau lần điểm danh hoặc xếp thi đầu tiên. Có thể chọn danh sách giả lập riêng cho từng tổ.")
        lesson=st.selectbox("Buổi điểm danh",group,format_func=lambda r:f"{r.session_date:%d/%m/%Y} · {r.shift} · Bài {r.stt} · Tổ {r.group_label}")
        sid=f"{lesson.stt}/{lesson.group_label}"
        if lesson.group_label.casefold()!="chung":
            team=lesson.group_label
            teams=data.setdefault("teams",{})
            roster=st.multiselect("Học viên tổ "+team,names,teams.get(team,[]),key=key+"team"+team,
                disabled=any(i.split("/",1)[-1]==team for i in attendance) and team in teams)
            if not roster:
                st.info("Chọn học viên của tổ trước khi điểm danh.")
                return
            if any(set(roster)&set(v) for k,v in teams.items() if k!=team):
                st.error("Có học viên thuộc tổ khác. Kiểm tra lại danh sách.")
                return
            teams[team]=roster
            if not set(attendance.get(sid,[]))<=set(roster):
                st.warning("Cần giữ các học viên đã có bản ghi vắng.")
                return
        else:roster=names
        absent=st.multiselect("Học viên vắng",roster,attendance.get(sid,[]),key=key+sid)
        st.write(f"Có mặt {len(roster)-len(absent)}/{len(roster)} · Đã ghi {len(attendance)}/{len(group)} buổi")
        if st.button("Lưu điểm danh",type="primary"):
            data.setdefault("attendance",{})[sid]=absent
            commit()
        table([{"Học viên":n,"Số buổi vắng":sum(n in a for a in attendance.values()),"Điểm":data.get("scores",{}).get(n)} for n in names],"danh_sach")
        return
    old=data.get("exam",{})
    mapping=getattr(base,"labels",{})
    def pick(label,values,k):
        opts=sorted(set(values))
        return st.selectbox(label,opts,index=opts.index(old[k]) if old.get(k) in opts else 0,
                            format_func=lambda x:mapping.get(x,x),key=key+k)
    last=max(r.session_date for r in group)
    day=st.date_input("Ngày thi",date.fromisoformat(old["day"]) if old else last+timedelta(days=7),key=key,format="DD/MM/YYYY")
    if not day:return
    exam=dict(day=day.isoformat(),shift=pick("Ca thi",SHIFTS,"shift"),room=pick("Phòng thi",[r.room for r in coded],"room"),
              watch=pick("Coi thi",[r.lecturer for r in coded],"watch"),mark=pick("Chấm thi",[r.lecturer for r in coded],"mark"))
    stage=st.selectbox("Tiến độ thi",STAGES,index=STAGES.index(old.get("stage",STAGES[0])),key=key+"stage")
    exam["stage"]=stage
    conflict=clash(coded,items,code,exam)
    if conflict:st.error("Trùng lớp, phòng hoặc người coi thi với "+labels[conflict])
    if day<=last:st.warning("Ngày thi phải sau buổi cuối theo quy tắc TEST.")
    if stage in STAGES[2:]:
        scores={n:st.number_input(n,0.0,10.0,data.get("scores",{}).get(n),step=0.1,key=key+n) for n in students(code,size)}
        if all(x is not None for x in scores.values()):
            st.metric("Điểm trung bình",f"{sum(scores.values())/size:.2f}")
            table([{"Học viên":n,"Điểm":x} for n,x in scores.items()],"ket_qua")
    if st.button("Lưu thông tin thi",disabled=bool(conflict or day<=last),type="primary"):
        if STAGES.index(stage)<STAGES.index(old.get("stage",STAGES[0])):
            st.warning("Không thể lùi trạng thái thi.")
            return
        if stage in STAGES[2:]:
            if None in scores.values():
                st.warning("Cần nhập đủ điểm.")
                return
            data["scores"]=scores
        data.update(exam=exam,size=size)
        commit()
