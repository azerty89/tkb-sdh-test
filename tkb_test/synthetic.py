"""Create a deterministic demonstration calendar using fictitious codes only."""
from collections import Counter, namedtuple
from datetime import date, timedelta

Row = namedtuple("Row","schedule_id session_date shift stt group_label lecturer room")


def schedule():
    rows = []
    start = date(2027,3,1)
    for i in range(32):
        for j in range(14 - int(i==31)):
            day = 2*j + i//16
            when = start + timedelta(days=(day//5)*7+day%5)
            split = j < (3 if i<29 else 2)
            for group in range(2 if split else 1):
                slot = i%16
                teacher = (slot%8)*2+group+(8 if slot>=8 else 0)+1
                rows.append(Row(f"TEST-{i+1:02}",when,"Sáng" if slot<8 else "Chiều",
                                j+1,str(group+1) if split else "Chung",
                                f"Giảng viên {teacher:02}",f"P{slot+1:02}{'AB'[group]}"))
    conflicts = []
    for attr in ("lecturer","room"):
        counts = Counter((r.session_date,r.shift,getattr(r,attr)) for r in rows)
        conflicts.extend(k for k,n in counts.items() if n>1)
    return rows, [], conflicts
