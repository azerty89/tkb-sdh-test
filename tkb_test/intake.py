"""Read the four-sheet faculty plan. Never evaluate spreadsheet formulas."""
from collections import defaultdict
from datetime import date,datetime,timedelta
import re
from synthetic import Row,SHIFTS

SHEETS=["1_GIAO_VU_KHOA_DIEN","2_TRUONG_BO_MON_DIEN","3_DANH_SACH_GIANG_VIEN","4_NGAY_LE_CA_HOC"]
RULES=dict(SANG="Sáng",CHIEU="Chiều",TOI="Tối",C1="C1",C2="C2")

def day(v):
    if isinstance(v,datetime):return v.date()
    if isinstance(v,date):return v
    return datetime.strptime(str(v).strip(),"%d/%m/%Y").date()

def value(v):
    s=" ".join(str(v or "").split())
    if len(s)>300 or "@" in s or s.startswith(("=","+","-")) or re.search(r"(?<!\d)0\d{9}(?!\d)",s):
        raise ValueError("Dữ liệu cần kiểm tra. Không dùng công thức hoặc liên hệ trong cột lịch.")
    return s

def options(rule):
    return [RULES[k.strip()] for k in value(rule).upper().split("+")]

def overlaps(a,b):
    return max(SHIFTS[a][0],SHIFTS[b][0])<min(SHIFTS[a][1],SHIFTS[b][1])

def read(book,prepare=False):
    if set(book.sheetnames)!=set(SHEETS):raise ValueError("Tệp cần đủ bốn trang tính phân công theo mẫu gốc.")
    a,b,c,d=[book[k] for k in SHEETS]
    def rows(sheet,start,width):
        if (sheet.max_row or 0)>10000:raise ValueError("Tệp vượt giới hạn dòng kiểm tra.")
        return list(sheet.iter_rows(min_row=start,max_col=width,values_only=True))
    plans=rows(a,5,19)
    part=rows(b,6,18)
    split=next((i for i,r in enumerate(part) if str(r[0]).startswith("PHẦN B")),None)
    if split is None:raise ValueError("Không có Phần B phân công bài giảng.")
    names={value(r[1]) for r in rows(c,5,2) if r[0] and r[1]}
    busy=[]
    for r in rows(d,5,10):
        if r[0]:
            busy.append((day(r[0]),day(r[1] or r[0]),value(r[2]),value(r[3])))
        if r[6] in SHIFTS:
            def minute(v):
                h,m=map(int,str(v).split(":")[:2])
                return 60*h+m
            if (minute(r[8]),minute(r[9]))!=SHIFTS[r[6]]:
                raise ValueError("Tệp có giờ ca khác cấu hình TEST.")
    titles=defaultdict(dict)
    lessons=defaultdict(dict)
    for line,r in enumerate(part[split+2:],split+8):
        if not r[0] or (not r[2] and not r[4] and not r[5]):continue
        code=value(r[0])
        try:
            idx=int(r[2])
            teachers=list(dict.fromkeys(value(v) for v in r[7:11] if v))
            hours=float(r[5])
            if idx<1 or idx in lessons[code] or not 0<hours<=24 or not teachers or not set(teachers)<=names or not value(r[12]):
                raise ValueError
            if r[4] not in ("LT","TH","Seminar") or r[6] not in ("Học chung","Tách theo số tổ"):raise ValueError
            if r[14]:raise ValueError("fixed")
            try:titles[code][str(idx)]=value(r[3])
            except ValueError:pass
            lessons[code][idx]=(r[4],r[6],hours,teachers,value(r[12]))
        except (TypeError,ValueError):raise ValueError(f"Dòng {line} Phần B cần kiểm tra bài, số giờ, phòng, giảng viên hoặc yêu cầu cố định.")
    courses={}
    for i,r in enumerate(plans):
        if not r[1]:continue
        code=value(r[1])
        if not code or code in courses or not value(r[6]) or not value(r[3]):raise ValueError(f"Dòng {i+5} Sheet 1 thiếu thông tin hoặc trùng mã.")
        p=part[i] if i<split else [None]*18
        start,end=day(p[4] or r[17]),day(p[5] or r[18])
        if start>end or start.year<1901 or end.year>2098:raise ValueError(f"Dòng {i+5} Sheet 1 có khung ngày không hợp lệ.")
        courses[code]=dict(subject=value(r[6]),cohort=value(r[3]),source=value(r[2]),start=start.isoformat(),end=end.isoformat(),
            location=value(r[10]),size=int(r[7] or 0),th=int(r[8] or 1),sem=int(r[9] or 1),weekday=value(p[6]),sat=value(p[16] or p[6]) if p[7]=="YES" else "",reason="")
        try:courses[code]["subject_code"]=value(r[5])
        except ValueError:pass
        if isinstance(r[11],(int,float)):courses[code]["credits"]=r[11]
        if not 1<=courses[code]["th"]<=60 or not 1<=courses[code]["sem"]<=60:raise ValueError("Dữ liệu số tổ không hợp lệ.")
    if set(lessons)-courses.keys():raise ValueError("Dữ liệu Phần B có mã không thuộc Sheet 1.")
    if prepare:
        return _build(courses,lessons,titles,busy,names,lambda pair:pair[1]["start"],True)
    def window(pair):
        info=pair[1]
        return (date.fromisoformat(info["end"])-date.fromisoformat(info["start"])).days
    best=None
    for priority in (lambda pair:pair[1]["start"],window,lambda pair:pair[1]["end"]):
        try:
            candidate=_build(courses,lessons,titles,busy,names,priority)
        except NoSlot:
            continue
        late=candidate[1]["late"]
        score=(sum(late.values()),len(late))
        if best is None or score<best[0]:best=(score,candidate)
        if not late:break
    if best is None:raise ValueError("Không có ca khả dụng để xếp hết bài.")
    return best[1]

class NoSlot(ValueError):
    pass

def _build(courses,lessons,titles,busy,names,course_order,prepare=False):
    from trip_solver import limits,missing_time
    schedule={"courses":courses}
    cfg=limits(schedule)
    used=defaultdict(list)
    by_staff=defaultdict(list)
    result=[]
    late=defaultdict(int)
    eligibility={}
    inherited=total=0
    for code,info in sorted(courses.items(),key=course_order):
        src=code
        path=set()
        while src not in lessons and src in courses and courses[src]["source"]:
            if src in path:raise ValueError("Dữ liệu mã nguồn có vòng lặp.")
            path.add(src)
            src=courses[src]["source"]
        reason=[]
        if not lessons.get(src):reason.append("Thiếu bài hoặc mã nguồn")
        if not info["weekday"] and not prepare:reason.append("Thiếu quy tắc ca")
        if reason:
            info["reason"]=" · ".join(reason)
            continue
        info["titles"]=titles[src]
        inherited+=int(src!=code)
        total+=len(lessons[src])
        start=date.fromisoformat(info["start"])
        end=date.fromisoformat(info["end"])
        weekday=options(info["weekday"]) if info["weekday"] else []
        sat=options(info["sat"]) if info["sat"] else []
        floor=(start,0)
        for idx,(kind,mode,hours,pool,room) in sorted(lessons[src].items()):
            eligibility.setdefault(code,{})[str(idx)]=pool
            count=(info["sem"] if kind=="Seminar" else info["th"]) if mode!="Học chung" else 1
            rooms=[v.strip() for v in room.split("&")]
            if len(rooms)>1 and rooms[-1].endswith(" - BMDLS"):
                rooms=[s if s.endswith(" - BMDLS") else s+" - BMDLS" for s in rooms]
            last=floor
            for g in range(count):
                place=rooms[g%len(rooms)] if count>1 else room
                if info["location"].startswith("Địa phương") and src!=code:
                    place=info["location"]+" · Chờ xác nhận phòng"
                if place=="BV108":place="BV 108"
                priority=pool[g%len(pool):]+pool[:g%len(pool)]
                if prepare:
                    result.append(Row(code,None,"",idx,str(g+1) if count>1 else "Chung",priority[0],place,info["subject"],info["cohort"],hours,kind))
                    continue
                key=info["cohort"].casefold()
                assigned=False
                for offset in range(370):
                    dt=floor[0]+timedelta(days=offset)
                    if dt.weekday()==6:continue
                    for shift in (sat if dt.weekday()==5 else weekday):
                        slot=(dt,SHIFTS[shift][0])
                        if slot<floor:continue
                        occupied=[r for r in used[dt] if overlaps(r.shift,shift)]
                        if any(r.room.casefold()==place.casefold() or (r.cohort.casefold()==key and not (r.schedule_id==code and r.stt==idx)) for r in occupied):continue
                        blocked=[who for first,final,who,ca in busy if first<=dt<=final and (ca not in SHIFTS or overlaps(ca,shift))]
                        if any(w.startswith("Tất cả") for w in blocked):continue
                        for person in priority:
                            if person in blocked:continue
                            identity=" ".join(person.split()).casefold()
                            nearby=by_staff[identity]
                            if sum(r.session_date==dt for r in nearby)>=cfg["cap"]:continue
                            entry=Row(code,dt,shift,idx,str(g+1) if count>1 else "Chung",person,place,info["subject"],info["cohort"],hours,kind)
                            if any(missing_time(schedule,cfg,entry,r) for r in nearby if abs((r.session_date-dt).days)<=3):continue
                            nearby.append(entry)
                            break
                        else:continue
                        used[dt].append(entry)
                        result.append(entry)
                        if dt>end:late[code]+=1
                        last=max(last,(dt,SHIFTS[shift][1]))
                        assigned=True
                        break
                    if assigned:break
                if not assigned:raise NoSlot("Không có ca khả dụng để xếp hết bài.")
            floor=last
    if not result:raise ValueError("Không có mã đủ điều kiện tạo lịch.")
    return (result if prepare else sorted(result,key=lambda r:(r.session_date,SHIFTS[r.shift],r.schedule_id,r.stt))),dict(courses=courses,roster=sorted(names),pools=eligibility,blocked=[[a.isoformat(),b.isoformat(),who,ca] for a,b,who,ca in busy],original=sum(map(len,lessons.values())),teachers=len(names),blocks=len(busy),lessons=total,inherited=inherited,late=dict(late))
