"""Versioned, pre-scheduled Excel imports for TEST only."""
from datetime import date,datetime
from io import BytesIO
from zipfile import ZipFile
from hashlib import sha256
import json
import streamlit as st
from openpyxl import Workbook,load_workbook
from openpyxl.styles import Font,PatternFill
from openpyxl.utils import get_column_letter
from synthetic import Row,SHIFTS
import shared_schedule as db
import dashboard as ui

PAGE="Thay lịch & khôi phục"
HEADER=("Mã lịch","Học phần","Lớp","Bài","Tổ","Loại","Giờ","Ngày","Ca","Phòng","Giảng viên")
def workbook(rows):
    wb=Workbook()
    ws=wb.active
    ws.title="Lịch"
    ws.append(HEADER)
    for i,c in enumerate(ws[1],1):
        c.fill=PatternFill("solid",fgColor="104958")
        c.font=Font(color="FFFFFF",bold=True)
        ws.column_dimensions[get_column_letter(i)].width=(17,38,22,9,10,13,9,17,14,26,34)[i-1]
    for r in rows:
        ws.append([r.schedule_id,r.subject,r.cohort,r.stt,r.group_label,r.kind,r.hours,r.session_date,r.shift,r.room,r.lecturer])
        ws.cell(ws.max_row,8).number_format="dd/mm/yyyy"
    ws.freeze_panes="B2"
    ws.auto_filter.ref=ws.dimensions
    out=BytesIO()
    wb.save(out)
    return out.getvalue()

def clean(x):
    if not isinstance(x,(str,int,float)) or isinstance(x,bool):raise ValueError
    v=" ".join(str(x).split())
    if not v or len(v)>160 or v.startswith(("=","+","-","@")):raise ValueError
    return v

def inspect_excel(raw,prepare=False):
    if len(raw)>2097152:raise ValueError("Tệp vượt 2 MB.")
    with ZipFile(BytesIO(raw)) as z:
        if len(z.infolist())>250 or sum(i.file_size for i in z.infolist())>24000000:raise ValueError("Tệp giải nén quá lớn.")
    book=load_workbook(BytesIO(raw),read_only=True,data_only=False,keep_links=False)
    try:
        if len(book.worksheets)!=1:
            import intake
            return intake.read(book,prepare=prepare)
        ws=book.worksheets[0]
        ws.reset_dimensions()
        it=ws.iter_rows()
        if tuple(c.value for c in next(it,()))!=HEADER:raise ValueError("Tiêu đề khác mẫu. Tải mẫu GĐ13 để đối chiếu.")
        seen=set()
        labels={}
        result=[]
        for i,line in enumerate(it,2):
            if not any(c.value is not None for c in line):continue
            try:
                if any(c.data_type in ("e","f") for c in line):raise ValueError
                code,subject,group,lesson,team,kind,hours,d,shift,room,teacher=[c.value for c in line]
                code,subject,group,team,kind,shift,room,teacher=map(clean,(code,subject,group,team,kind,shift,room,teacher))
                if isinstance(d,datetime):d=d.date()
                if not isinstance(d,date):d=datetime.strptime(d.strip(),"%d/%m/%Y").date()
                if not 1901<=d.year<=2099:raise ValueError
                n=int(clean(lesson))
                h=float(clean(hours).replace(",","."))
                if not 0<h<=24 or n<1 or shift not in SHIFTS:raise ValueError
            except (ValueError,AttributeError,TypeError,OverflowError):
                raise ValueError(f"Dòng {i} không hợp lệ. Kiểm tra đủ 11 ô, bài nguyên dương, giờ, ngày và ca. Không dùng công thức.") from None
            if labels.setdefault(code,(subject,group))!=(subject,group):
                raise ValueError(f"Dòng {i} dùng lại mã cho học phần hoặc lớp khác.")
            if (code,n,team) in seen:raise ValueError(f"Dòng {i} trùng mã lịch, bài và tổ.")
            seen.add((code,n,team))
            result.append(Row(code,d,shift,n,team,teacher,room,subject,group,h,kind))
        if not result:raise ValueError("Không có buổi học.")
        if len(json.dumps(encode(result),ensure_ascii=False).encode())>1000000:
            raise ValueError("Dữ liệu lịch sau chuyển đổi vượt 1 MB.")
        return sorted(result,key=lambda r:(r.session_date,SHIFTS[r.shift],r.schedule_id,r.stt)),{}
    finally:book.close()

def parse(raw):
    return inspect_excel(raw)[0]

def plan_summary(plan):
    catalog=plan["courses"]
    pending=[{"Mã lịch":k,"Học phần":v["subject"],"Lớp":v["cohort"],"Địa điểm":v["location"],"Cần bổ sung":v["reason"]} for k,v in catalog.items() if v["reason"]]
    st.subheader("Phân công đầu kỳ · 4 trang tính")
    st.write(f'{len(catalog)} mã · {plan["teachers"]} giảng viên · {plan["original"]} bài gốc · {plan["lessons"]} bài sau kế thừa')
    if pending:
        st.warning(f"{len(pending)} mã chờ bổ sung. Lưu trong danh mục phiên bản, chưa đưa vào lịch giảng.")
        st.dataframe(pending,hide_index=True,width="stretch")
    if plan["late"]:
        st.warning(f'{sum(plan["late"].values())} lượt theo tổ vượt hạn dự kiến. Kiểm tra ngày trước khi áp dụng.')
        st.dataframe([{"Mã lịch":k,"Hạn":catalog[k]["end"],"Lượt vượt hạn":n} for k,n in plan["late"].items()],hide_index=True)
    st.caption("Đề xuất xếp theo thứ tự bài, mỗi tổ một lượt ca. Dùng khung ca, ngày nghỉ và danh sách giảng viên. Cần kiểm tra phòng địa phương, di chuyển và các ghi chú tự do.")
    with st.expander("Toàn bộ danh mục đầu kỳ"):
        st.dataframe([{"Mã":k,"Môn":v["subject"],"Lớp":v["cohort"],"Nguồn":v["source"],"Địa điểm":v["location"],"Sĩ số":v["size"],"Từ":v["start"],"Đến":v["end"]} for k,v in catalog.items()],hide_index=True)

def encode(rows):
    return [list(r._replace(session_date=r.session_date.isoformat())) for r in rows]

def decode(records):
    return [Row(*x)._replace(session_date=date.fromisoformat(x[1])) for x in records]

def collisions(rows):
    slots={}
    for r in rows:
        for what,name in [("Giảng viên",r.lecturer),("Phòng",r.room),("Lớp",r.cohort)]:
            group=slots.setdefault((r.session_date,what,name.casefold()),[])
            for other in group:
                s,t=SHIFTS[r.shift],SHIFTS[other.shift]
                if max(s[0],t[0])>=min(s[1],t[1]):continue
                if what=="Lớp" and r.group_label!=other.group_label and "chung" not in (r.group_label.lower(),other.group_label.lower()):continue
                yield {"Ngày":r.session_date,"Trùng":what,"Tên":name,"Buổi 1":f"{other.schedule_id} · {other.stt} · Tổ {other.group_label} · {other.shift}","Buổi 2":f"{r.schedule_id} · {r.stt} · Tổ {r.group_label} · {r.shift}"}
            group.append(r)

def call(op,**kw):
    if op!="term_head" and st.session_state.get("role")!="Giáo vụ":raise PermissionError
    return db.signed_calendar(history=dict(op=op,**kw))

def manage(head,rows):
    st.title(PAGE)
    st.caption("Chỉ TEST · Nhận phân công đầu kỳ 4 sheet hoặc lịch đã xếp 1 sheet. Tệp gốc không lưu trên Supabase. Lịch mới hiển thị cho người xem TEST.")
    st.write("Đang dùng",head["label"],"·",len({r.schedule_id for r in rows}),"mã lịch ·",len(rows),"buổi")
    if not db.use_bridge():
        st.warning("Chỉ phát hành khi có kết nối Supabase TEST.")
        return
    if not head["origin"] and db.use_bridge() and not st.session_state.get("_legacy_ready"):
        st.warning("Hãy lưu hoặc nhận lịch chung và xử lý bản nháp trước khi đổi lịch.")
        return
    if head.get("plan") and not head["plan"].get("single"):plan_summary(head["plan"])
    mode=st.radio("Thao tác",["Thay toàn bộ lịch","Khôi phục lịch cũ"],horizontal=True)
    args=dict(base=head["rev"])
    if mode!="Khôi phục lịch cũ":
        sample=[Row("HP01",date(2027,3,8),"Sáng",1,"Chung","Giảng viên A","Phòng A","Học phần mẫu","Lớp A",3,"LT")]
        st.download_button("Tải mẫu Excel",workbook(sample),"Mau_lich_TEST.xlsx")
        st.download_button("Xuất lịch đang xem",workbook(rows),"Lich_TEST.xlsx")
        st.info("Chọn trực tiếp tệp Phan_cong_giang_day_dau_ky.xlsx (4 sheet). Giữ nguyên các sheet, không cần chuyển mẫu. Hệ thống tạo lịch đề xuất. Email và điện thoại không đưa vào phiên bản lịch.")
        st.write("Nếu dùng mẫu lịch 1 sheet, mỗi dòng là một buổi theo tổ. Thay dòng mẫu, giữ tiêu đề và một trang tính. Mỗi mã ứng với một học phần và lớp. Dùng Chung nếu không chia tổ.")
        st.caption("Ngày dd/mm/yyyy · Ca Sáng, Chiều, C1, C2 hoặc Tối · Tệp .xlsx ≤ 2 MB · Dữ liệu chuyển đổi ≤ 1 MB. Không nhập email, số điện thoại hoặc điểm.")
        ss=st.session_state
        cache=ss.get("_excel_preview")
        uploader=f'upload_{ss.get("upload_seq",0)}'
        upload=st.file_uploader("Chọn lịch Excel mới",type=["xlsx"],max_upload_size=2,key=uploader)
        if upload:
            raw=sha256(upload.getvalue()).digest()
            if not cache or cache[1]!=raw:
                ss.pop("_excel_preview",None)
                file_bytes=upload.getvalue()
                try:
                    new,plan=inspect_excel(file_bytes)
                    if len(json.dumps([encode(new),plan],ensure_ascii=False).encode())>1000000:raise ValueError("Dữ liệu vượt 1 MB.")
        
                except ValueError as exc:
                    st.error(str(exc) if str(exc).startswith(("Dòng","Tệp","Dùng","Tiêu đề","Không có","Dữ liệu")) else "Không đọc được tệp Excel.")
                    return
                except Exception:
                    st.error("Không đọc được tệp .xlsx. Lịch hiện tại được giữ nguyên.")
                    return
                cache=(upload.name,raw,new,plan)
                ss._excel_preview=cache
        if not cache:return
        filename,raw,new,plan=cache
        st.warning("XEM TRƯỚC EXCEL · Chưa thay lịch chung. Chuyển mục sẽ trở về lịch đang dùng.")
        st.text(filename)
        st.caption("Dùng Bỏ bản xem trước để xóa dữ liệu đã đọc trong phiên. Khi quay lại, hãy kiểm tra lại phương án trước khi áp dụng.")
        if st.button("Bỏ bản xem trước"):
            ss.pop("_excel_preview",None)
            ss.upload_seq=ss.get("upload_seq",0)+1
            st.rerun()
        title=st.text_input("Tên phiên bản",value=filename.rsplit(".",1)[0][:80],max_chars=80,key="title_"+raw.hex()).strip()
        if plan:
            from travel_ui import preview
            if st.checkbox("Xếp lại với điều kiện tùy chỉnh trước khi nhập"):
                baseline=plan
                new,plan=preview(new,plan,upload=True)
                if plan is baseline:
                    st.info("Tạo và kiểm tra phương án trước khi áp dụng.")
                    return
            body=json.dumps([encode(new),plan],ensure_ascii=False).encode()
            if len(body)>1000000:
                st.error("Dữ liệu vượt 1 MB.")
                return
            raw+=body
            plan_summary(plan)
            st.download_button("Tải lịch đề xuất",workbook(new),"Lich_de_xuat_TEST.xlsx")
            args["plan"]=plan
        st.subheader(f"{len({r.schedule_id for r in new})} mã lịch · {len(new)} buổi")
        ui.table(new)
        from itertools import islice
        teacher_conflicts=list(islice((c for c in collisions(new) if c["Trùng"]=="Giảng viên"),100))
        if teacher_conflicts:
            st.error("Không thể áp dụng. Cùng giảng viên phải dạy các tổ ở ca không chồng giờ.")
            st.dataframe(teacher_conflicts,hide_index=True)
            return
        warnings=list(islice(collisions(new),100))
        if warnings:
            st.warning("Có lịch trùng. Xem tối đa 100 cảnh báo và kiểm tra trước khi duyệt.")
            st.dataframe(warnings,hide_index=True)
        if plan and not st.checkbox("Tôi đã xem danh mục chờ bổ sung và các cảnh báo của lịch đề xuất",key="review_"+sha256(raw).hexdigest()):
            return
        if not title:
            st.info("Điền tên phiên bản trước khi duyệt.")
            return
        st.text(f'Đang dùng #{head["rev"]} · {head["label"]} → Dự kiến #{head["rev"]+1} · {title}')
        st.caption("Sau khi áp dụng, lịch Excel có lịch giảng và hồ sơ riêng. Sau khi lưu, chọn Điều chỉnh lịch hoặc Phân công giảng dạy để sửa từng buổi.")
        args.update(label=title,records=encode(new))
        op="term_new"
        token=sha256(raw+title.encode()).hexdigest()
        st.info("Lịch mới có hồ sơ và điểm danh riêng. Lịch cũ vẫn có thể khôi phục. Xếp tự động cần tệp phân công 4 sheet.")
    else:
        options=[x for x in call("term_list")["items"] if x["origin"]!=head["origin"]]
        if not options:
            st.info("Chưa có phiên bản khác.")
            return
        target=st.selectbox("Chọn lịch để khôi phục",options,format_func=lambda x:f'#{x["rev"]} · {x["label"]} · {x["n"] or 540} buổi · {x["stamp"]} · {x["editor"]}')
        args.update(target=target["origin"])
        token=str(target["origin"])
        op="term_restore"
    actor=st.session_state.get("staff_id")
    if actor:
        st.text("Người thực hiện · "+actor)
        args["editor"]=actor
    else:
        actor=st.text_input("Tên người thực hiện (tự khai)",max_chars=55,placeholder="Nhập tên của anh rồi nhấn Enter").strip()
        args["editor"]="Tự khai · "+actor
        if not actor:
            st.warning("Cần nhập tên người thực hiện ở ô ngay phía trên để mở nút Áp dụng.")
    confirm=st.checkbox("Tôi đã kiểm tra và đồng ý đổi lịch chung TEST",key=f'approve_{head["rev"]}_{token}')
    if st.button("Áp dụng cho toàn bộ TEST",type="primary",disabled=not (confirm and actor)):
        try:
            reply=call(op,**args)
        except (db.Conflict,OSError):
            st.error("Chưa xác nhận được kết quả lưu. Bấm Kiểm tra phiên bản để đọc lại lịch chung trước khi thử lại.")
            st.button("Kiểm tra phiên bản")
            return
        if reply["rev"]!=head["rev"]+1:raise db.SyncError
        st.session_state.term_notice=True
        st.rerun()

def route():
    ss=st.session_state
    head=call("term_head") if db.use_bridge() else dict(rev=0,origin=0,label="Lịch gốc 2027")
    if ss.get("term_rev",0)!=head["rev"]:
        resume=ss.pop("_resume",None)
        if (ss.get("_drafts") or ss.get("_asdraft")) and not resume:
            st.warning("Lịch chung đã đổi phiên bản. Các sửa đổi chưa lưu trên bản cũ chưa được áp dụng.")
        keep={k:ss[k] for k in ("role","staff_id","term_notice","_future") if k in ss}
        ss.clear()
        ss.update(keep)
        if resume and resume[0]==head["rev"]:
            if resume[1]:ss[f'term_page_{head["rev"]}']=resume[1]
            if resume[2]:ss["_course"]=resume[2]
    ss.term_rev=head["rev"]
    ss.term_origin=head["origin"]
    notice=ss.pop("term_notice",False)
    if notice:st.success(notice if isinstance(notice,str) else "Đã đổi lịch chung TEST. Phiên bản trước vẫn được lưu.")
    if not head["origin"]:return head
    rows=decode(head["records"])
    admin=ss.role=="Giáo vụ"
    if ss.role=="Giảng viên":
        person=db.signed_calendar(history="directory")["staff"].get(ss.staff_id)
        rows=[r for r in rows if r.lecturer==person]
    import academic_test as academic,office_test_ui as office
    import term_tools as tt
    import planning17 as pl
    from trip_solver import assignment as ts_assignment
    tools=[tt.EDIT,tt.ASSIGN,tt.AUTO,tt.EXPORT]
    with st.sidebar:
        ui.brand()
        st.text(f'#{head["rev"]} · {head["label"]}')
        pages=["Lịch giảng"]
        if admin:
            pages=[academic.PAGES[0],pl.CAT,pl.PLAN,tt.ASSIGN,tt.AUTO,tt.EDIT,"Lịch giảng",pl.TRAVEL,
                *academic.PAGES[1:],"Hồ sơ học phần","Hàng đợi nhắc việc",tt.EXPORT,pl.HISTORY,PAGE]
            if "_go17" in ss:ss[f"term_page_{ss.term_rev}"]=ss.pop("_go17")
            if f"term_page_{ss.term_rev}" not in ss:ss[f"term_page_{ss.term_rev}"]="Lịch giảng"
        page=st.radio("Điều hướng",pages,key=f"term_page_{ss.term_rev}")
        if st.button("Đăng xuất"):
            ss.clear()
            st.rerun()
    if admin:
        navkey=f"quick_{ss.term_rev}"
        def jump():
            if ss.get(navkey):ss["_go17"]=ss[navkey]
            ss[navkey]=None
        st.selectbox("Chuyển mục nhanh",pages,index=None,placeholder="Đang ở · "+page,
                     key=navkey,on_change=jump,label_visibility="collapsed")
    st.subheader(f'#{head["rev"]} · Lịch Excel')
    st.text(head["label"])
    st.caption(f'Đang dùng trên TEST · Nguồn #{head["origin"]} · {len(rows)} lượt hiển thị')
    if admin and page!=PAGE and ss.get("_excel_preview"):
        st.warning("Còn một bản Excel chưa áp dụng trong Thay lịch & khôi phục.")
        st.text(ss._excel_preview[0])
    if st.button("Cập nhật lịch chung"):st.rerun()
    if admin:
        st.caption("Lịch đã duyệt dùng cho điểm danh, báo cáo và nhắc việc. Phân công và phương án chỉ có hiệu lực sau khi duyệt lịch.")
        active=head.get("plan") or {}
        pending=[x for x in rows if ts_assignment(active,x) and ts_assignment(active,x)["main"]!=x.lecturer]
        if pending:
            with st.expander(f"{len(pending)} lượt có người dạy khác phân công chính"):
                st.dataframe([{"Mã":x.schedule_id,"Bài":x.stt,"Tổ":x.group_label,"Đã duyệt":x.lecturer,
                    "Phân công chính":ts_assignment(active,x)["main"]} for x in pending],hide_index=True)
        if active.get("staged"):st.caption("Có kế hoạch đầu kỳ chưa duyệt · Xem trong Phân công giảng dạy.")
        if ss.get("_asdraft") and page!=tt.ASSIGN:
            st.warning("Còn phân công chưa lưu. Mở Phân công giảng dạy để lưu hoặc bỏ nháp.")
            if page in (tt.AUTO,PAGE,tt.EDIT,pl.PLAN):st.stop()
    if admin and ss.get("_drafts") and page!=tt.EDIT:
        st.warning("Bản nháp chưa lưu · "+", ".join(ss["_drafts"])+". Lịch giảng, xếp lại và báo cáo đang dùng bản đã lưu.")
        if page in (PAGE,tt.AUTO,tt.ASSIGN,pl.PLAN):
            st.info("Lưu hoặc hoàn tác trong Điều chỉnh lịch trước khi thay lịch.")
            st.stop()
    if admin and page in (tt.EDIT,tt.ASSIGN,tt.AUTO,"Lịch giảng"):
        import trip_solver as ts
        issues=list(ts.staff_issues(rows,head.get("plan")))
        if issues:
            with st.expander(f'Kiểm tra lịch đã lưu #{head["rev"]} · {len(issues)} cảnh báo toàn kỳ'):
                st.caption("Cảnh báo trên lịch chung trước khi sửa. Mỗi trường hợp vượt ca được tính một lần cho mỗi người mỗi ngày.")
                def describe(x):
                    return f"{x.session_date:%d/%m/%Y} · {x.shift} · {x.schedule_id} · Bài {x.stt} · Tổ {x.group_label}"
                st.dataframe([{"Lỗi":kind,"Giảng viên":x.lecturer,"Buổi trước":describe(y),"Buổi sau":describe(x)} for kind,x,y in issues],hide_index=True)
    if admin and page==pl.PLAN:pl.training(head,rows)
    elif admin and page in (pl.CAT,pl.HISTORY,pl.TRAVEL):pl.overview(head,rows,page)
    elif page==PAGE:manage(head,rows)
    elif admin and page in tools:tt.render(head,rows,page)
    elif page=="Lịch giảng":
        st.title(page)
        if rows:
            st.caption(f"{len({r.schedule_id for r in rows})} mã lịch · {len(rows)} buổi")
            ui.calendar_view(rows,rows[0].session_date)
        else:st.info("Chưa có lịch khớp tên giảng viên.")
    elif admin:
        labels={r.schedule_id:f"{r.subject} · {r.cohort}" for r in rows}
        today=st.date_input("Ngày đối chiếu TEST",ui.vietnam_today()) or ui.vietnam_today()
        if page in academic.PAGES:
            academic.render(page,rows,labels,today,office.read(rows) if page==academic.PAGES[0] else {},rows)
        else:
            (office.files if page=="Hồ sơ học phần" else office.queue)(rows,labels,today,office.read(rows))
    st.stop()
