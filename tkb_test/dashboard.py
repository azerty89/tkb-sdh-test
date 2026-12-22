from calendar import Calendar
from datetime import date, timedelta
from html import escape
import streamlit as st
from synthetic import SHIFTS

DAYS = ['T2','T3','T4','T5','T6','T7','CN']


def start():
    from pathlib import Path
    st.html(Path(__file__).with_name("style.css"))
    st.html('<div class="testline"><strong>TEST</strong>Lịch mô phỏng · Không gửi thư thật · Không ghi vào hệ thống chính</div>')


def brand():
    st.html("""<div class="brand">
    Giáo vụ Sau đại học<small>Dược lý · Dược lâm sàng</small></div>""")


def cards(items):
    return ''.join(f'<div class="slot s{sum(r.schedule_id.encode())%4}"><b>{escape(r.shift)} · {escape(r.subject)}</b>'
                   f'<small>{escape(r.cohort)} · {escape(r.kind)} · Bài {r.stt} · Tổ {escape(r.group_label)}</small><small>{escape(r.lecturer)} · {escape(r.room)}</small></div>'
                   for r in items)


def table(items):
    st.dataframe([{"Ngày":r.session_date,"Ca":r.shift,"Mã lịch":r.schedule_id,"Học phần":r.subject,"Lớp":r.cohort,"Bài":r.stt,"Loại":r.kind,"Giờ":r.hours,
                   "Tổ":r.group_label,"Giảng viên":r.lecturer,"Phòng":r.room}
                  for r in items],hide_index=True,width="stretch",height=310)


def daily(rows, today):
    return [r for r in rows if r.session_date==today]


def overview(rows,today,tasks,jobs):
    current=daily(rows,today)
    due=sorted([(date.fromisoformat(t["due"]),t["title"]) for t in tasks.values()
                if t["status"] not in ("approved","done","received")] +
               [(j["due"],j["title"]) for j in jobs if not j["done"]])
    a,b,c=st.columns(3)
    a.metric("Lịch theo tổ hôm nay",len(current))
    b.metric("Chờ phản hồi",sum(t["status"]=="sent" for t in tasks.values()))
    c.metric("Đến hạn hoặc quá hạn",sum(day<=today for day,_ in due))
    monday=today-timedelta(days=today.weekday())
    counts=[len(daily(rows,monday+timedelta(days=i))) for i in range(7)]
    bars=''.join(f'<div>{n}<i style="height:{105*n/max(1,max(counts)):.0f}px"></i>{label}</div>'
                 for n,label in zip(counts,DAYS))
    todo=''.join(f'<div class="entry">{escape(title)}<span>{d:%d/%m}</span></div>' for d,title in due[:4])
    st.html(f'<div class="pair"><div class="panel"><h3>Lịch theo tổ trong tuần · {monday:%d/%m} – {monday+timedelta(days=6):%d/%m}</h3>'
            f'<div class="bars">{bars}</div></div><div class="panel"><h3>Việc cần làm</h3>{todo or "Đã hoàn tất"}</div></div>')
    st.subheader("Lịch giảng hôm nay")
    if current:
        table(current)
    else:
        st.info("Hôm nay không có lịch giảng.")


def work(rows,today,jobs):
    left,right=st.columns([1.25,1])
    with right:
        st.subheader("Việc cá nhân")
        with st.form("add",clear_on_submit=True):
            name=st.text_input("Tên công việc",max_chars=120)
            due=st.date_input("Hạn xử lý",today,format="DD/MM/YYYY")
            if st.form_submit_button("Tạo công việc",type="primary"):
                if name.strip() and due:
                    jobs.append(dict(title=name.strip(),due=due,done=False))
                else:
                    st.warning("Nhập tên và hạn xử lý.")
        for i,j in sorted(enumerate(jobs),key=lambda pair:pair[1]["due"]):
            j["done"]=st.checkbox(f'{j["due"]:%d/%m} · {j["title"]}',value=j["done"],key=f'job{i}')
        st.caption("Đánh dấu để hoàn thành. Việc cá nhân chỉ lưu trong phiên, tách riêng bản sao email.")
    with left:
        d=st.date_input("Lịch trong ngày",today,format="DD/MM/YYYY")
        st.html(cards(daily(rows,d)) or "Ngày này không có lịch.")


def vietnam_today():
    from datetime import datetime, timezone
    return datetime.now(timezone(timedelta(hours=7))).date()

def calendar_view(rows,today=None):
    # Older callers supply the simulation clock or first session.
    today=vietnam_today()
    rows=sorted(rows,key=lambda r:r.session_date)
    initial=today if not rows or rows[0].session_date<=today<=rows[-1].session_date else rows[0].session_date
    ss=st.session_state
    ss.setdefault("focus_day",initial)
    if not ss.focus_day:
        ss.focus_day=today
    mode=st.radio("Chế độ xem",["Ngày","Tuần","Tháng","Danh sách"],index=1,horizontal=True)
    catalog={r.schedule_id:f"{r.subject} · {r.cohort} · {r.schedule_id}" for r in rows}
    with st.expander(f"Danh mục {len(catalog)} mã lịch"):
        summary=[]
        for key in sorted(catalog):
            part=[r for r in rows if r.schedule_id==key]
            summary.append({"Mã":key,"Học phần":part[0].subject,"Lớp":part[0].cohort,
                            "Từ":part[0].session_date,"Đến":part[-1].session_date,
                            "Bài":len({r.stt for r in part}),"Dòng":len(part),"Giờ theo tổ":sum(r.hours for r in part)})
        st.dataframe(summary,hide_index=True,width="stretch")
    def focus():
        ss.jump=True
    a,b=st.columns(2)
    teacher=a.selectbox("Giảng viên",["Tất cả"]+sorted({r.lecturer for r in rows if r.lecturer}),on_change=focus)
    code=b.selectbox("Học phần · Lớp · Mã lịch",["Tất cả"]+sorted(catalog),format_func=lambda k:catalog.get(k,k),on_change=focus)
    room=st.selectbox("Phòng học hoặc địa điểm",["Tất cả"]+sorted({r.room for r in rows if r.room}),on_change=focus)
    items=[r for r in rows if teacher in ("Tất cả",r.lecturer) and code in ("Tất cả",r.schedule_id)
           and room in ("Tất cả",r.room)]
    if ss.pop("jump",False):
        ss.focus_day=items[0].session_date if items and (teacher!="Tất cả" or code!="Tất cả" or room!="Tất cả") else initial
    if not items:
        st.info("Không có lịch phù hợp. Thử đặt một bộ lọc về Tất cả.")
        return
    st.caption(f"{len(items)} dòng · {items[0].session_date:%d/%m/%Y} – {items[-1].session_date:%d/%m/%Y}")
    if mode=="Danh sách":
        if items:
            table(items)
        else:
            st.info("Không có lịch phù hợp.")
        return

    def move(step):
        d=ss.focus_day or today
        if not step:
            d=vietnam_today()
        elif mode=="Tháng":
            d=(d.replace(day=1)+timedelta(days=32 if step>0 else -1)).replace(day=1)
        else:
            d+=timedelta(days=step*(7 if mode=="Tuần" else 1))
        ss.focus_day=d

    def first_session():
        ss.focus_day=items[0].session_date

    with st.container(horizontal=True):
        st.button("‹ Trước",on_click=move,args=(-1,))
        st.button("Hôm nay",on_click=move,args=(0,))
        st.button("Sau ›",on_click=move,args=(1,))
        d=st.date_input("Ngày xem",min_value=date(1900,1,1),max_value=date(2100,12,31),key="focus_day",format="DD/MM/YYYY",label_visibility="collapsed",width=170)
        st.button("Buổi đầu tiên",on_click=first_session)
    if not d:
        st.info("Chọn ngày xem.")
        return
    st.caption(f"Hôm nay (giờ Việt Nam) · {today:%d/%m/%Y}  |  Đang xem · {d:%d/%m/%Y}  |  Viền xanh đánh dấu ngày đang xem.")
    if d<items[0].session_date or d>items[-1].session_date:
        st.info("Ngày đang xem nằm ngoài khoảng lịch đã lọc. Chọn Buổi đầu tiên để trở về lịch.")
    if mode=="Ngày":
        st.html(cards(daily(items,d)) or "Không có lịch phù hợp.")
    elif mode=="Tháng":
        st.subheader(f"Tháng {d.month}/{d.year}")
        html=''.join(f'<b>{label}</b>' for label in DAYS)
        for day in Calendar().itermonthdates(d.year,d.month):
            n=len(daily(items,day))
            css="activeDay" if day==d else ""
            html+=f'<div class="{css}">{day.day}<small>{n or "–"}</small></div>' if day.month==d.month else '<span></span>'
        st.html('<div class="month">'+html+'</div>')
        st.caption("Số dòng lịch theo tổ mỗi ngày. Chọn ngày xem và chuyển sang Ngày để xem chi tiết.")
    else:
        monday=d-timedelta(days=d.weekday())
        st.caption("Mở + ca để xem các buổi còn lại. Màu thẻ phân biệt các mã lịch.")
        html=""
        for i,label in enumerate(DAYS):
            day=monday+timedelta(days=i)
            group=daily(items,day)
            css="activeDay" if day==d else ""
            html+=f'<div class="day {css}"><header>{label} · {day:%d/%m}</header>'
            for shift in SHIFTS:
                part=[r for r in group if r.shift==shift]
                if part:
                    html+=cards(part[:1])
                    if len(part)>1:
                        html+=f'<details><summary>+{len(part)-1} ca {shift.lower()}</summary>{cards(part[1:])}</details>'
            html+='</div>' if group else 'Trống</div>'
        st.html('<div class="week">'+html+'</div>')


def full_term(rows):
    import csv
    from io import StringIO
    st.subheader("Toàn bộ 32 lịch")
    st.caption("08/03 – 18/11/2027 · Lịch TEST dùng ngày mô phỏng.")
    catalog={r.schedule_id:f"{r.subject} · {r.cohort} · {r.schedule_id}" for r in rows}
    code=st.selectbox("Chọn mã lịch hoặc gõ tên học phần",["Tất cả"]+sorted(catalog),
                      key="term_code_"+st.session_state.role,format_func=lambda k:catalog.get(k,"Tất cả 32 mã lịch"))
    selected=[r for r in rows if code=="Tất cả" or r.schedule_id==code]
    st.write(f"**{len(selected)} dòng theo tổ** · {len({(r.schedule_id,r.stt) for r in selected})} bài · {sum(r.hours for r in selected):g} giờ theo tổ")
    buf=StringIO()
    writer=csv.writer(buf)
    writer.writerow(["Mã lịch","Học phần","Lớp","Ngày","Ca","Bài","Loại","Tổ","Giờ","Giảng viên","Phòng"])
    for r in selected:
        writer.writerow([r.schedule_id,r.subject,r.cohort,r.session_date,r.shift,r.stt,r.kind,r.group_label,r.hours,r.lecturer,r.room])
    st.download_button("Tải lịch đang xem (CSV)",buf.getvalue().encode("utf-8-sig"),"lich_TEST.csv","text/csv")
    expand=code!="Tất cả" or st.checkbox("Hiện tất cả các buổi trên một trang")
    if not expand:
        st.caption("Chạm vào từng mã để xem từ buổi đầu đến buổi cuối.")
    for key in sorted({r.schedule_id for r in selected}):
        part=[r for r in selected if r.schedule_id==key]
        with st.expander(f"{catalog[key]} · {len(part)} dòng",expanded=expand):
            html=""
            for r in part:
                begin,end=SHIFTS[r.shift]
                html+=(f'<div class="slot s{int(key[-2:])%4}"><b>{DAYS[r.session_date.weekday()]} · {r.session_date:%d/%m/%Y} · {r.shift} '
                       f'({begin//60:02}:{begin%60:02}–{end//60:02}:{end%60:02})</b>'
                       f'Bài {r.stt} · {r.kind} · Tổ {r.group_label} · {r.hours:g} giờ'
                       f'<small>{r.lecturer or "Chưa có GV"} · {r.room or "Chưa có phòng"}</small></div>')
            st.html(html)
