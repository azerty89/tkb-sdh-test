"""Calendar fixture with shifted dates and synthetic resource identifiers."""
from collections import namedtuple
from datetime import date, timedelta
from itertools import combinations
from pathlib import Path
import json

Row = namedtuple("Row","schedule_id session_date shift stt group_label lecturer room subject cohort hours kind")
SHIFTS={"Sáng":(480,690),"Chiều":(810,1010),"C1":(810,930),"C2":(930,1140),"Tối":(990,1230)}
NAMES=[
    "Thực hành Dược lâm sàng","Điều trị chuyên khoa","Chăm sóc dược",
    "Dược động học lâm sàng","Thông tin thuốc","Quản lý tương tác thuốc",
    "DUE","Thực hành DLS nâng cao","Nghiên cứu Dược lâm sàng",
    "Đánh giá sử dụng thuốc tại bệnh viện","Tương tác và sai sót dùng thuốc",
    "Phân tích đơn thuốc","Thực hành DLS tại bệnh viện","Điều trị hô hấp và tiêu hóa"]
SUBJECTS=[1,2,3,4]*3+[1,3,5,6,7,8,5,6,7,8,9,3,5,4,10,11,3,12,13,14]
CLASSES=[1,2,3,4,5,5,5,5,6,6,6,6,7,7,7,7,7,7,8,8,8,8,9,9,10,10,11,12,13,12,12,12]


def schedule():
    rows=[]
    for code,offset,shift,lesson,group,teacher,room,units,kind in json.loads(
            Path(__file__).with_name("demo32.json").read_text()):
        rows.append(Row(f"TEST-{code:02}",date(2027,3,8)+timedelta(days=offset),
                        tuple(SHIFTS)[shift],lesson,str(group) if group else "Chung",
                        f"GV {teacher:02}" if teacher else "",f"P{room:02}" if room else "",
                        NAMES[SUBJECTS[code-1]-1],f"Lớp {CLASSES[code-1]:02}",units/2,
                        ("LT","TH","Seminar")[kind]))
    rows.sort(key=lambda r:(r.session_date,SHIFTS[r.shift],r.schedule_id,r.stt))
    return rows,[],live_conflicts(rows)


def live_conflicts(rows):
    conflicts=[]
    for a,b in combinations(rows,2):
        if a.session_date!=b.session_date:
            continue
        x,y=SHIFTS[a.shift],SHIFTS[b.shift]
        if max(x[0],y[0])<min(x[1],y[1]):
            for key in ("lecturer","room"):
                if getattr(a,key) and getattr(a,key)==getattr(b,key):
                    conflicts.append((a,b,key))
    return conflicts
