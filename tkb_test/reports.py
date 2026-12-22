"""Generate TEST documents from approved session rows only, entirely in memory."""
from io import BytesIO
from itertools import groupby
from synthetic import SHIFTS

LABEL="GIÁO VỤ SAU ĐẠI HỌC   /   TEST"
NOTE="Dữ liệu mô phỏng · Giờ theo tổ, chưa quy đổi định mức · Không dùng để phát hành"
FIELDS=("Ngày","Ca","Khung giờ","Bài","Loại","Tổ","Giờ","Giảng viên","Phòng")


def select(rows,code=None,cohort=None,teacher=None):
    return [r for r in rows if (not code or r.schedule_id==code)
            and (not cohort or r.cohort==cohort) and (not teacher or r.lecturer==teacher)]


def line(r):
    time="–".join(f"{m//60:02}:{m%60:02}" for m in SHIFTS[r.shift])
    return (r.session_date,r.shift,time,r.stt,r.kind,r.group_label,r.hours,r.lecturer,r.room)


def grouped(rows,key):
    for k,items in groupby(sorted(rows,key=key),key):
        yield k,list(items)


def summary(part):
    return (len(part),*(sum(r.hours for r in part if r.kind==kind) for kind in ("LT","TH","Seminar")),
            sum(r.hours for r in part))


def excel(rows,scope):
    from openpyxl import Workbook
    from openpyxl.styles import Font,Alignment,PatternFill
    from openpyxl.utils import get_column_letter
    wb=Workbook()
    wb.remove(wb.active)
    def sheet(name,headers,widths,data):
        ws=wb.create_sheet(name)
        ws.sheet_view.showGridLines=False
        for i,width in enumerate(widths,1):
            ws.column_dimensions[get_column_letter(i)].width=width
        for i,value in enumerate((LABEL+"     •     "+name.upper(),scope,NOTE),1):
            ws.merge_cells(start_row=i,start_column=1,end_row=i,end_column=len(headers))
            cell=ws.cell(i,1,value)
            cell.font=Font(name="Calibri",size=14 if i==1 else 11,bold=i==1,color="FFFFFF" if i==1 else "174660")
            cell.fill=PatternFill("solid",fgColor="122E49" if i==1 else "E7F3F4")
            cell.alignment=Alignment(vertical="center",wrap_text=True)
            ws.row_dimensions[i].height=32
        ws.append(headers)
        for values in data:
            ws.append(values)
        for cells in ws.iter_rows(min_row=4):
            n=cells[0].row
            ws.row_dimensions[n].height=32 if "Học phần" in headers else 23
            for cell in cells:
                cell.font=Font(name="Calibri",size=11,bold=n==4,color="FFFFFF" if n==4 else "14324B")
                cell.fill=PatternFill("solid",fgColor="00776E" if n==4 else ("EFF6FA" if n%2==0 else "FFFFFF"))
                cell.alignment=Alignment(vertical="center",wrap_text=True)
                if cell.is_date:
                    cell.number_format="dd/mm/yyyy"
        ws.auto_filter.ref=f"A4:{get_column_letter(len(headers))}{ws.max_row}"
        ws.freeze_panes="B5"
        ws.print_title_rows="1:4"
        ws.page_setup.orientation="landscape"
        ws.sheet_properties.pageSetUpPr.fitToPage=True
        ws.page_setup.fitToWidth=1
        ws.page_setup.fitToHeight=0
    total=("Dòng","LT","TH","Seminar","Tổng giờ")
    sheet("Lịch giảng",("Mã lịch","Học phần","Lớp")+FIELDS,
          [14,50,40,15,11,17,8,13,10,9,46,54],
          ((r.schedule_id,r.subject,r.cohort)+line(r) for r in rows))
    sheet("Theo giảng viên",("Giảng viên","Số mã lịch")+total,[46,16,12,12,12,15,16],
          ((k,len({r.schedule_id for r in part}))+summary(part)
           for k,part in grouped(rows,lambda r:r.lecturer)))
    sheet("Theo mã lịch",("Mã lịch","Học phần","Lớp")+total,[15,50,40,10,10,10,14,14],
          ((k,part[0].subject,part[0].cohort)+summary(part)
           for k,part in grouped(rows,lambda r:r.schedule_id)))
    out=BytesIO()
    wb.save(out)
    return out.getvalue()


def word(rows,scope):
    from docx import Document
    from docx.shared import Cm,Pt,RGBColor
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    doc=Document()
    sec=doc.sections[0]
    from docx.enum.section import WD_ORIENT
    sec.orientation=WD_ORIENT.LANDSCAPE
    sec.page_width,sec.page_height=Cm(29.7),Cm(21)
    sec.left_margin=sec.right_margin=Cm(1.4)
    sec.top_margin=sec.bottom_margin=Cm(2)
    normal=doc.styles["Normal"]
    normal.font.name="Arial"
    normal.font.size=Pt(9)
    normal.paragraph_format.space_after=Pt(3)
    normal.paragraph_format.space_before=Pt(3)
    sec.header.paragraphs[0].add_run(LABEL).bold=True
    sec.footer.paragraphs[0].add_run(NOTE).font.size=Pt(8)
    first=True
    for key,part in grouped(rows,lambda r:r.schedule_id):
        for i in range(0,len(part),18):
            heading=doc.add_heading(f"{key}  ·  {part[0].subject}",level=1)
            heading.paragraph_format.page_break_before=not first
            first=False
            doc.add_paragraph(f"{part[0].cohort}   /   {scope}")
            doc.add_paragraph(f"{len(part)} dòng đã lọc · {sum(r.hours for r in part):g} giờ theo tổ     |     Phần {i//18+1}/{(len(part)+17)//18} của mã lịch")
            table=doc.add_table(rows=0,cols=len(FIELDS))
            table.autofit=False
            widths=[2.6,1.7,2.7,1.1,2,1.4,1.1,6.2,7.7]
            for col,width in zip(table.columns,widths):
                col.width=Cm(width)
            for n,values in enumerate([FIELDS]+[line(r) for r in part[i:i+18]]):
                row=table.add_row()
                props=row._tr.get_or_add_trPr()
                props.append(OxmlElement("w:cantSplit"))
                if not n:props.append(OxmlElement("w:tblHeader"))
                cells=row.cells
                for j,(cell,value) in enumerate(zip(cells,values)):
                    cell.width=Cm(widths[j])
                    fill=OxmlElement("w:shd")
                    fill.set(qn("w:fill"),"006D69" if not n else ("E6F2F5" if n%2 else "F6F9FC"))
                    cell._tc.get_or_add_tcPr().append(fill)
                    text=value.strftime("%d/%m/%Y") if n and j==0 else str(value)
                    run=cell.paragraphs[0].add_run(text)
                    run.bold=not n
                    run.font.size=Pt(8.5)
                    if not n:
                        run.font.color.rgb=RGBColor.from_string("FFFFFF")
    out=BytesIO()
    doc.save(out)
    return out.getvalue()


def show(rows,version="",plan=None):
    import streamlit as st
    st.title("Báo cáo & xuất lịch")
    st.caption(NOTE)
    if st.session_state.get("calendar_draft"):
        st.warning("Đang có bản nháp. Tệp chỉ gồm lịch đã duyệt trong phiên.")
    codes={r.schedule_id:f"{r.schedule_id} · {r.subject}" for r in rows}
    choices=[""]+sorted(codes)
    current=st.session_state.get("_course") if version else None
    code=st.selectbox("Mã lịch và học phần",choices,index=choices.index(current) if current in codes else 0,format_func=lambda k:codes.get(k,"Tất cả"))
    cohort=st.selectbox("Lớp",[""]+sorted({r.cohort for r in rows}),format_func=lambda k:k or "Tất cả")
    teacher=st.selectbox("Giảng viên",[""]+sorted({r.lecturer for r in rows}),key="report_teacher",format_func=lambda k:k or "Tất cả")
    part=select(rows,code,cohort,teacher)
    if not part:
        st.info("Không có buổi khớp các bộ lọc. Chọn lại lớp hoặc giảng viên.")
        return
    scope=" · ".join(filter(None,[code,cohort,teacher])) or "Toàn học kỳ"
    if version:scope=version+" · "+scope
    a,b,c=st.columns(3)
    a.metric("Mã lịch",len({r.schedule_id for r in part}))
    b.metric("Dòng lịch",len(part))
    c.metric("Giờ theo tổ",f"{sum(r.hours for r in part):g}")
    from hup_form import form_bytes,supplement
    if version and plan and not any(c.get("titles") for c in plan["courses"].values()):
        st.info("Phiên bản này chưa lưu nội dung bài và tín chỉ. Chọn lại Excel gốc để bổ sung khi xuất Word. Lịch chung giữ nguyên.")
        file=st.file_uploader("Bổ sung thông tin Mẫu 1.1 từ Excel 4 sheet",type=["xlsx"],max_upload_size=2)
        if file:
            try:plan=supplement(rows,file.getvalue())
            except Exception:
                st.error("Tệp chưa khớp học phần, lớp, bài, tổ và giờ của phiên bản này.")
                return
            st.success("Đã đối chiếu tệp. Ngày, ca, giảng viên và phòng lấy từ lịch đang dùng.")
    st.subheader("Thời khóa biểu · Mẫu 1.1")
    st.caption("Kế hoạch giảng dạy và lịch chi tiết theo mã lớp. Chọn một mã để tải riêng.")
    with st.expander("Chuyên ngành và người ký"):
        program=st.text_input("Chuyên ngành","Dược lý – dược lâm sàng",max_chars=100)
        dean=st.text_input("Trưởng khoa",max_chars=80)
        officer=st.text_input("Giáo vụ khoa",max_chars=80)
    missing=sum(not (plan or {}).get("courses",{}).get(r.schedule_id,{}).get("titles",{}).get(str(r.stt)) for r in part)
    if missing:st.warning(f"{missing} lượt thiếu tên bài. Word ghi số bài và loại giờ. Kiểm tra mã học phần và tín chỉ trước khi dùng.")
    if teacher:st.warning("Bản lọc theo giảng viên chỉ tổng hợp các buổi đang chọn.")
    @st.cache_data(scope="session",max_entries=3,show_spinner="Đang tạo Mẫu 1.1…",ttl=300)
    def make(snapshot,label,metadata,sign):
        from synthetic import Row
        items=[Row(*x) for x in snapshot]
        return excel(items,label),form_bytes(items,metadata,label,*sign)
    x,w=make(tuple(tuple(r) for r in part),scope,plan,(dean,officer,program))
    import re
    name="TKB_TEST_"+re.sub(r"[^\w-]+","_",scope)[:90]
    mime="application/vnd.openxmlformats-officedocument."
    st.download_button("Tải Word",w,name+".docx",mime+"wordprocessingml.document",type="primary",on_click="ignore")
    st.download_button("Tải Excel",x,name+".xlsx",mime+"spreadsheetml.sheet",on_click="ignore")
