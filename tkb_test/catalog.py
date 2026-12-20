"""TEST assignment workbooks. All imported values are matched to the session roster."""
from io import BytesIO
from zipfile import ZipFile
from changes import identity,problems
from openpyxl import Workbook,load_workbook
from openpyxl.styles import Font,PatternFill
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.utils import get_column_letter

HEADER=("Mã lịch","Học phần","Lớp","Bài","Tổ","Loại","Giờ","Ngày TEST","Ca","Phòng","GV hiện tại","GV mới")


def fields(r):
    return (r.schedule_id,r.subject,r.cohort,r.stt,r.group_label,r.kind,r.hours,
            r.session_date.strftime("%d/%m/%Y"),r.shift,r.room,r.lecturer)


def template(rows,roster):
    book=Workbook()
    sheet=book.active
    sheet.title="Phân công"
    sheet.append(HEADER)
    for r in rows:
        sheet.append((*fields(r),r.lecturer))
    sheet.freeze_panes="B2"
    sheet.auto_filter.ref=sheet.dimensions
    valid=DataValidation(type="list",formula1=f"INDIRECT(\"'Giảng viên'!$A$2:$A${len(roster)+1}\")",allow_blank=False)
    valid.showErrorMessage=True
    valid.error="Chỉ chọn giảng viên TEST."
    sheet.add_data_validation(valid)
    valid.add(f"L2:L{len(rows)+1}")
    for row in sheet.iter_rows(min_row=2):
        row[-1].fill=PatternFill("solid",fgColor="FFF0BB")
    guide=book.create_sheet("Danh mục")
    guide.append(["Mã lịch","Học phần","Lớp","Số bài","Dòng tổ","Số giờ"])
    for code in sorted({r.schedule_id for r in rows}):
        part=[r for r in rows if r.schedule_id==code]
        guide.append([code,part[0].subject,part[0].cohort,len({r.stt for r in part}),len(part),sum(r.hours for r in part)])
    staff=book.create_sheet("Giảng viên")
    staff.append(["Giảng viên","Giờ trước khi sửa"])
    for teacher in roster:
        staff.append([teacher,sum(r.hours for r in rows if r.lecturer==teacher)])
    for tab,widths in [(sheet,[15,50,40,8,10,14,9,17,13,54,46,46]),(guide,[15,50,40,12,12,12]),(staff,[48,24])]:
        for i,width in enumerate(widths,1):
            tab.column_dimensions[get_column_letter(i)].width=width
            cell=tab.cell(1,i)
            cell.font=Font(bold=True,color="FFFFFF")
            cell.fill=PatternFill("solid",fgColor="00776E" if i==12 else "12334F")
        tab.row_dimensions[1].height=26
    out=BytesIO()
    book.save(out)
    return out.getvalue()


def parse(raw,rows,roster):
    try:
        if len(raw)>2_000_000:
            raise ValueError
        with ZipFile(BytesIO(raw)) as archive:
            files=archive.infolist()
            if len(files)>80 or sum(f.file_size for f in files)>8_000_000 or any(
                    f.filename.lower().endswith(".bin") or "externallinks" in f.filename.lower() for f in files):
                raise ValueError
        book=load_workbook(BytesIO(raw),read_only=True,data_only=False,keep_links=False)
        try:
            sheet=book["Phân công"]
            if (sheet.max_row or 0)>len(rows)+1 or (sheet.max_column or 0)>len(HEADER):
                return [],["Thừa dòng hoặc cột. Giữ nguyên kích thước mẫu TEST."]
            sheet.reset_dimensions()
            data=list(sheet.iter_rows(values_only=True,max_col=len(HEADER),max_row=len(rows)+2))
        finally:
            book.close()
    except Exception:
        return [],["Không đọc được mẫu .xlsx TEST. Hãy tải mẫu mới, không dùng macro hoặc liên kết ngoài."]
    if not data or data[0]!=HEADER:
        return [],["Sai tiêu đề trang Phân công. Hãy dùng mẫu TEST."]
    lookup={identity(r):r for r in rows}
    seen=set()
    errors=[]
    plan=[]
    for n,v in enumerate(data[1:],2):
        if all(x is None for x in v):
            continue
        key=(v[0],v[3],str(v[4]))
        r=lookup.get(key)
        if r is None or type(v[3]) is not int:
            errors.append(f"Dòng {n} · Mã lịch, bài hoặc tổ không hợp lệ.")
        elif key in seen:
            errors.append(f"Dòng {n} · Lặp mã lịch, bài và tổ.")
        else:
            seen.add(key)
            if v[:4]+(str(v[4]),)+v[5:-1]!=fields(r):
                errors.append(f"Dòng {n} · Dữ liệu gốc thay đổi. Chỉ sửa cột GV mới trên mẫu mới nhất.")
            elif v[-1] not in roster:
                errors.append(f"Dòng {n} · Chọn giảng viên mới từ danh sách TEST.")
            elif v[-1]!=r.lecturer:
                plan.append((r,r._replace(lecturer=v[-1])))
    if len(seen)!=len(rows):
        errors.append(f"Thiếu {len(rows)-len(seen)} dòng theo mã lịch, bài và tổ.")
    return ([] if errors else plan),errors


def inspect_plan(rows,plan,blocks,locks,policy):
    changed={identity(old) for old,_ in plan}
    if len(changed)!=len(plan):
        return ["Có buổi bị lặp."]
    fixed=[r for r in rows if identity(r) not in changed]
    errors=[]
    for old,new in plan:
        if old not in rows or new!=old._replace(lecturer=new.lecturer):
            return ["Lịch đã thay đổi, cần tải lại mẫu."]
        for msg in problems(fixed+[old],old,new,blocks,locks,policy):
            errors.append(f"{old.schedule_id} · bài {old.stt} · tổ {old.group_label} · {msg}")
        fixed.append(new)
    return errors


def show(rows,roster):
    import streamlit as st
    from rules import preview
    ss=st.session_state
    st.title("Danh mục & nhập Excel")
    st.caption("TEST · Lịch mô phỏng. Xem bản sao tại Phiên bản lịch.")
    if "import_notice" in ss:
        st.success(ss.pop("import_notice"))
    courses,classes,staff=st.columns(3)
    courses.metric("Học phần",len({r.subject for r in rows}))
    classes.metric("Lớp",len({r.cohort for r in rows}))
    staff.metric("Giảng viên",len(roster))
    source=st.radio("Thao tác",["Tra cứu","Nhập Excel","Đổi GV trực tiếp"],horizontal=True)
    plan=[]
    if source=="Nhập Excel":
        st.write("Tải mẫu của phiên hiện tại. Chỉ sửa cột **L · GV mới** màu vàng, giữ đủ 540 dòng rồi tải lên để đối chiếu.")
        st.caption("Mẫu này áp dụng cho 32 mã TEST có sẵn. Không tải dữ liệu cá nhân hoặc tệp phân công thật của trường.")
        st.download_button("Tải mẫu phân công TEST",template(rows,roster),"Phan_cong_TEST.xlsx",
                           "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",on_click="ignore")
        upload=st.file_uploader("Chọn tệp .xlsx đã chỉnh",type=["xlsx"],max_upload_size=2,
                               key=f"sheet_{ss.get('import_version',0)}")
        if upload is None:
            return
        plan,errors=parse(upload.getvalue(),rows,roster)
        if errors:
            st.error("Tệp chưa hợp lệ. Chưa thay đổi lịch.")
            st.dataframe({"Lỗi":errors},hide_index=True,width="stretch")
            return
        if not plan:
            st.info("Tệp hợp lệ. Không có thay đổi phân công.")
            return
    else:
        def choose(name,values):
            return st.selectbox(name,[""]+sorted(set(values)),format_func=lambda k:k or "Tất cả")
        subject=choose("Học phần",[r.subject for r in rows])
        part=[r for r in rows if not subject or subject==r.subject]
        cohort=choose("Lớp",[r.cohort for r in part])
        part=[r for r in part if not cohort or cohort==r.cohort]
        teacher=choose("Giảng viên",[r.lecturer for r in part])
        part=[r for r in part if not teacher or teacher==r.lecturer]
        st.caption(f"{len(set(r.schedule_id for r in part))} mã lịch · {len(part)} dòng · {sum(r.hours for r in part):g} giờ theo tổ")
        if source=="Tra cứu":
            st.dataframe([dict(zip(HEADER[:-1],fields(r))) for r in part],hide_index=True,width="stretch")
            return
        from availability import label
        selected=st.multiselect("Chọn các buổi cần đổi",range(len(part)),format_func=lambda i:label(part[i]),
                                key=f"pick_{subject}_{cohort}_{teacher}_{ss.get('import_version',0)}_{len(ss.changes)}")
        target=st.selectbox("Giảng viên nhận",roster)
        plan=[(part[i],part[i]._replace(lecturer=target)) for i in selected if part[i].lecturer!=target]
        if not plan:
            st.info("Chọn buổi và giảng viên khác người đang dạy.")
            return
    st.subheader(f"Đối chiếu {len(plan)} thay đổi")
    st.dataframe([{"Mã lịch":r.schedule_id,"Bài":r.stt,"Tổ":r.group_label,"Ngày":r.session_date,
                   "Ca":r.shift,"Từ":r.lecturer,"Sang":n.lecturer,"Giờ":r.hours}
                  for r,n in plan],hide_index=True,width="stretch")
    errors=inspect_plan(rows,plan,ss.busy,ss.locks,ss.policy)
    if ss.get("calendar_draft"):
        errors.append("Hãy duyệt hoặc bỏ bản nháp đang mở trước khi nhập.")
    if errors:
        st.error("Chưa thể áp dụng. Toàn bộ lịch vẫn giữ nguyên.")
        st.dataframe({"Lý do":errors},hide_index=True,width="stretch")
        return
    preview(rows,plan,ss.policy)
    st.caption("Chưa kiểm tra điều kiện chuyên môn. Có thể hoàn tác cả nhóm trong Điều chỉnh lịch.")
    if st.button("Duyệt phân công TEST",type="primary"):
        ss.changes=ss.changes+plan
        ss.batch_sizes[len(ss.changes)]=len(plan)
        ss.import_version=ss.get("import_version",0)+1
        ss.import_notice=f"Đã đổi giảng viên cho {len(plan)} buổi. Lịch và báo cáo đã cập nhật trong phiên."
        st.rerun()
