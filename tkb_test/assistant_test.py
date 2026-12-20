"""Read-only Vietnamese query and recovery rehearsal on TEST."""
import json,re,unicodedata
from datetime import date,timedelta
from hashlib import sha256
import streamlit as st
import academic_test as academic
import changes,versions,office_test_ui as office
from synthetic import live_conflicts

PAGES=["Trợ lý giáo vụ","Kiểm tra và sao lưu"]
EXAMPLES=["Hôm nay ai dạy ở đâu?","Lịch tuần này","Hồ sơ nào quá hạn?","Môn nào chưa xếp thi?","Ai dạy nhiều giờ nhất?","Lịch ngày 15/03/2027"]
def norm(s):
    return " ".join(re.findall(r"[a-z0-9]+",unicodedata.normalize("NFD",s.lower().replace("đ","d")).encode("ascii","ignore").decode()))

def answer(query,rows,files,ops,today):
    q=norm(query)
    if re.search(r"\b(sua|doi|xoa|gui|chuyen|cap nhat|luu|huy|them)\b",q):
        raise ValueError("Trợ lý chỉ tra cứu. Mở màn hình nghiệp vụ để thay đổi dữ liệu.")
    ids=set(re.findall(r"\btest (\d+)\b",q))
    if ids:
        wanted={"TEST-"+n.zfill(2) for n in ids}
        if not wanted.issubset({r.schedule_id for r in rows}):raise ValueError("Không có mã lịch này.")
        rows=[r for r in rows if r.schedule_id in wanted]
    labels={r.schedule_id:r.subject+" · "+r.cohort for r in rows}
    if any(t in q for t in ["qua han","ho so","chua nop"]):
        result=[]
        for k,v in labels.items():
            for key,item in files[k]["items"].items():
                if item["state"] not in office.PENDING:continue
                d=date.fromisoformat(item["due"])
                if "qua han" in q and d>=today:continue
                if "chua nop" in q and item["state"]!="missing":continue
                result.append({"Học phần":v,"Tài liệu":office.DOCS[key],"Hạn":d,"Trạng thái":office.STATUS[item["state"]]})
        return "Hồ sơ cần xử lý",sorted(result,key=lambda x:x["Hạn"])
    if re.search(r"\bthi\b",q):
        result=[]
        for k,v in labels.items():
            e=ops.get(k,{}).get("exam",{})
            if "chua" in q and e:continue
            result.append({"Học phần":v,"Trạng thái":e.get("stage","Chưa xếp"),"Ngày":e.get("day",""),"Ca":e.get("shift","")})
        return "Tình hình thi",result
    start=end=None
    match=re.search(r"\b(\d{1,2})[/-](\d{1,2})[/-](\d{4})\b",query)
    if match:
        try:start=end=date(*map(int,reversed(match.groups())))
        except ValueError:raise ValueError("Ngày không hợp lệ.")
    elif "tuan nay" in q or "tuan sau" in q:
        start=today-timedelta(days=today.weekday())+timedelta(days=7 if "tuan sau" in q else 0)
        end=start+timedelta(days=6)
    elif "hom nay" in q:start=end=today
    elif "mai" in q.split():start=end=today+timedelta(days=1)
    elif re.search(r"\b(ngay|thang|tuan)\b",q):raise ValueError("Dùng ngày dạng 15/03/2027, tuần này hoặc tuần sau.")
    if start:rows=[r for r in rows if start<=r.session_date<=end]
    period=f"{start:%d/%m} – {end:%d/%m/%Y}" if start else "Cả kỳ"
    if "gio" in q.split() and any(x in q for x in ("nhieu","tong","gio giang","bao nhieu")):
        stats=sorted(academic.workload(rows),key=lambda x:-x["Giờ theo tổ"])
        if "nhat" in q and stats:stats=[s for s in stats if s["Giờ theo tổ"]==stats[0]["Giờ theo tổ"]]
        return "Giờ theo tổ · "+period,stats
    if not (ids or start or any(t in q.split() for t in ("lich","day","phong","hoc"))):
        raise ValueError("Chưa rõ yêu cầu. Chọn câu mẫu hoặc nhập mã TEST-01 đến TEST-32.")
    return "Lịch giảng · "+period,[{"Ngày":r.session_date,"Ca":r.shift,"Giảng viên":r.lecturer,"Phòng":r.room,"Học phần":r.subject,"Lớp":r.cohort,"Tổ":r.group_label} for r in rows]

def pack(raw,files,ops):
    payload={"format":"SDH-TEST-12","calendar":raw,"documents":{k:v["items"] for k,v in files.items()},"operations":ops["items"]}
    return json.dumps(payload,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode()

def rehearse(buf,base):
    obj=json.loads(buf)
    if obj["format"]!="SDH-TEST-12":raise ValueError
    rows=changes.apply_history(base,versions.decode(obj["calendar"],base)["changes"])
    ids={r.schedule_id for r in rows}
    if len(rows)!=540 or len(ids)!=32 or set(obj["documents"])!=ids or not set(obj["operations"])<=ids:raise ValueError
    for docs in obj["documents"].values():
        if set(docs)!=set(office.DOCS):raise ValueError
        for item in docs.values():
            date.fromisoformat(item["due"])
            if item["state"] not in office.STATUS:raise ValueError
    for k,data in obj["operations"].items():
        size=data.get("size",12)
        if type(size)!=int or not 1<=size<=60:raise ValueError
        people=set(academic.students(k,size))
        for name,n in data.get("scores",{}).items():
            if name not in people or type(n) not in (int,float) or not 0<=n<=10:raise ValueError
        for absent in data.get("attendance",{}).values():
            if not set(absent)<=people:raise ValueError
        if "exam" in data:
            exam=data["exam"]
            date.fromisoformat(exam["day"])
            if exam["stage"] not in academic.STAGES or exam["shift"] not in academic.SHIFTS:raise ValueError
    return rows

def render(page,rows,base,today):
    if st.session_state.get("role")!="Giáo vụ":return
    st.title(page)
    files=office.read(rows)
    ops=academic.load()
    if page==PAGES[0]:
        st.caption(f"Tra cứu theo mẫu trên lịch đang xem · Ngày mô phỏng {today:%d/%m/%Y} · Không gửi dữ liệu đến AI bên ngoài")
        choices=["Tất cả"]+sorted({r.lecturer for r in rows})
        name=st.selectbox("Giảng viên",choices)
        course=st.selectbox("Học phần",["Tất cả"]+sorted({r.subject for r in rows}))
        sample=st.selectbox("Câu hỏi mẫu",EXAMPLES)
        query=st.text_input("Câu hỏi riêng (ưu tiên nếu có)",max_chars=160).strip() or sample
        part=[r for r in rows if name in ("Tất cả",r.lecturer) and course in ("Tất cả",r.subject)]
        try:title,results=answer(query,part,files,ops["items"],today)
        except ValueError as exc:
            st.warning(str(exc))
            return
        st.subheader(f"{title} · {len(results)} dòng")
        academic.table(results,"tra_cuu")
        return
    buf=pack(versions.current(base,st.session_state),files,ops)
    restored=rehearse(buf,base)
    if set(restored)!=set(rows):raise ValueError
    st.success("Đọc lại bản sao thành công · 32 lịch · 540 buổi · 32 hồ sơ")
    st.caption("Chứa lịch đang xem, trạng thái hồ sơ, điểm danh, thi, điểm và nhắc việc giả lập. Không chứa mật khẩu, danh mục tên hay nhật ký chỉnh sửa.")
    st.download_button("Tải bản sao TEST",buf,"giao_vu_TEST.json","application/json")
    st.caption("SHA-256 · "+sha256(buf).hexdigest())
    st.subheader("Thử khôi phục trong bộ nhớ")
    st.caption("Đọc và đối chiếu tệp, không ghi đè Supabase. Khôi phục lịch chung tại Nhật ký & khôi phục.")
    upload=st.file_uploader("Bản sao giáo vụ TEST",type=["json"])
    if upload:
        try:
            if upload.size>2000000:raise ValueError
            raw=upload.getvalue()
            old=rehearse(raw,base)
            st.success(f"Đọc được {len(old)} buổi · {len(set(rows)-set(old))} dòng lịch hiện tại khác bản sao.")
            st.info("Trùng khớp toàn bộ tệp" if raw==buf else "Nội dung tệp khác bản hiện tại.")
        except (KeyError,ValueError,TypeError,AttributeError,IndexError,RecursionError,OverflowError):
            st.error("Tệp sai cấu trúc, vượt 2 MB hoặc không khớp bộ lịch TEST.")
