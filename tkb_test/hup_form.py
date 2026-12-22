from __future__ import annotations

import os
import re
import zipfile
from datetime import date
from typing import Dict, List, Optional
from xml.sax.saxutils import escape



def _safe_filename_part(s: str) -> str:
    s = (s or "").strip()
    s = re.sub(r'[\\/:*?"<>|]+', "_", s)
    return s or "TKB"


def _fmt_num(x: float) -> str:
    if abs(x - round(x)) < 1e-6:
        return str(int(round(x)))
    return f"{x:g}"


def _fmt_dmy(d: Optional[date]) -> str:
    if not d:
        return ""
    return f"{d.day}/{d.month}/{d.year}"


def _fmt_dm(d: Optional[date]) -> str:
    if not d:
        return ""
    return f"{d.day}/{d.month}"


def _p_xml(
    runs: List[tuple],
    align: str = "left",
    before: int = 0,
    after: int = 60,
    line: int = 240,
    page_break_before: bool = False,
) -> str:
    """
    Build a <w:p> element.
    Each item in runs: (text, bold, italic, size_half_pt, underline)
    Splits any newlines safely into separate paragraphs or handles single paragraph text.
    """
    jc = f'<w:jc w:val="{align}"/>' if align != "left" else ""
    pb = "<w:pageBreakBefore/>" if page_break_before else ""
    ppr = f'<w:pPr>{pb}<w:spacing w:before="{before}" w:after="{after}" w:line="{line}" w:lineRule="auto"/>{jc}</w:pPr>'

    r_xml_list = []
    for item in runs:
        text = str(item[0]) if item[0] is not None else ""
        bold = item[1] if len(item) > 1 else False
        italic = item[2] if len(item) > 2 else False
        sz = item[3] if len(item) > 3 else 24
        underline = item[4] if len(item) > 4 else False
        b_tag = "<w:b/><w:bCs/>" if bold else ""
        i_tag = "<w:i/><w:iCs/>" if italic else ""
        u_tag = '<w:u w:val="single"/>' if underline else ""
        rpr = (
            f'<w:rPr><w:rFonts w:ascii="Times New Roman" w:hAnsi="Times New Roman" w:cs="Times New Roman"/>'
            f'{b_tag}{i_tag}{u_tag}<w:sz w:val="{sz}"/><w:szCs w:val="{sz}"/></w:rPr>'
        )
        r_xml_list.append(f'<w:r>{rpr}<w:t xml:space="preserve">{escape(text)}</w:t></w:r>')

    return f"<w:p>{ppr}{''.join(r_xml_list)}</w:p>"


def _multiline_ps(
    text: str,
    align: str = "left",
    bold: bool = False,
    italic: bool = False,
    sz: int = 22,
    before: int = 20,
    after: int = 20,
) -> str:
    lines = [ln for ln in (text or "").replace("\r\n", "\n").split("\n")]
    if not lines:
        lines = [""]
    return "".join(
        _p_xml([(ln, bold, italic, sz, False)], align=align, before=before, after=after, line=230)
        for ln in lines
    )


def _cell_xml(
    content_xml: str,
    width_dxa: int,
    grid_span: int = 1,
    v_merge: Optional[str] = None,
    fill: Optional[str] = None,
    valign: str = "center",
    mar_top: int = 60,
    mar_bot: int = 60,
    mar_left: int = 90,
    mar_right: int = 90,
) -> str:
    gs_tag = f'<w:gridSpan w:val="{grid_span}"/>' if grid_span > 1 else ""
    if v_merge == "restart":
        vm_tag = '<w:vMerge w:val="restart"/>'
    elif v_merge == "continue":
        vm_tag = "<w:vMerge/>"
    else:
        vm_tag = ""
    shd_tag = f'<w:shd w:val="clear" w:color="auto" w:fill="{fill}"/>' if fill else ""
    mar_tag = (
        f'<w:tcMar><w:top w:w="{mar_top}" w:type="dxa"/><w:bottom w:w="{mar_bot}" w:type="dxa"/>'
        f'<w:left w:w="{mar_left}" w:type="dxa"/><w:right w:w="{mar_right}" w:type="dxa"/></w:tcMar>'
    )
    tcpr = f'<w:tcPr><w:tcW w:w="{width_dxa}" w:type="dxa"/>{gs_tag}{vm_tag}{shd_tag}{mar_tag}<w:vAlign w:val="{valign}"/></w:tcPr>'
    return f"<w:tc>{tcpr}{content_xml}</w:tc>"


def _tbl_borders(bordered: bool = True) -> str:
    val = "single" if bordered else "none"
    sz = ' w:sz="4" w:space="0" w:color="000000"' if bordered else ""
    sides = ("top", "left", "bottom", "right", "insideH", "insideV")
    inner = "".join(f'<w:{s} w:val="{val}"{sz}/>' for s in sides)
    return f"<w:tblBorders>{inner}</w:tblBorders>"


def _compute_total_formula_str(
    course: CourseInfo,
    course_sessions: List[ScheduledSession],
    legacy_v11_total_formula: bool = False,
) -> str:
    so_to_th = max(1, int(course.so_to_th or 1))
    so_to_sem = max(1, int(course.so_to_sem or course.so_to_th or 1))

    lt_plan = float(course.hours_lt or 0.0) + float(getattr(course, "hours_bt", 0.0) or 0.0)
    if legacy_v11_total_formula:
        lt_s = _fmt_num(lt_plan)
        th_s = _fmt_num(course.hours_th)
        sem_s = _fmt_num(course.hours_sem)
        parts = [lt_s] if lt_plan > 0 else []
        if course.hours_th > 0:
            parts.append(f"{th_s}x{so_to_th}" if so_to_th > 1 else th_s)
        if course.hours_sem > 0:
            parts.append(f"{sem_s}x{so_to_sem}" if so_to_sem > 1 else sem_s)
        return "+".join(parts) if parts else "0"

    # Accurate split-group calculation based on actual scheduled sessions
    by_stt_type: Dict[tuple, List[ScheduledSession]] = {}
    for s in course_sessions:
        key = (s.stt, (s.hour_type or "LT").upper(), s.content)
        by_stt_type.setdefault(key, []).append(s)

    lt_sum = 0.0
    th_shared = 0.0
    th_split = 0.0
    th_split_n = so_to_th
    sem_shared = 0.0
    sem_split = 0.0
    sem_split_n = so_to_sem

    for (_stt, htype, _cnt), grp in by_stt_type.items():
        # Distinct groups in this lesson
        n_grp = len(grp)
        unit_hrs = grp[0].hours if grp else 0.0
        # If multiple rows for same stt with Chung -> e.g. split half-shift sum
        if all((x.group_label or "").lower() in ("chung",) or (x.group_label or "").lower().startswith("phần") for x in grp):
            total_u = sum(x.hours for x in grp)
            is_split = False
        else:
            total_u = unit_hrs
            is_split = n_grp > 1

        if htype in ("LT", "BT"):
            lt_sum += sum(x.hours for x in grp) if not is_split else total_u * n_grp
        elif htype == "SEMINAR":
            if is_split:
                sem_split += total_u
                sem_split_n = max(sem_split_n, n_grp)
            else:
                sem_shared += total_u
        else:  # TH
            if is_split:
                th_split += total_u
                th_split_n = max(th_split_n, n_grp)
            else:
                th_shared += total_u

    if not course_sessions:
        lt_sum, th_shared, sem_shared = lt_plan, course.hours_th, course.hours_sem

    parts = []
    if lt_sum > 0:
        parts.append(_fmt_num(lt_sum))
    if th_shared > 0:
        parts.append(_fmt_num(th_shared))
    if th_split > 0:
        parts.append(f"{_fmt_num(th_split)}x{th_split_n}")
    if sem_shared > 0:
        parts.append(_fmt_num(sem_shared))
    if sem_split > 0:
        parts.append(f"{_fmt_num(sem_split)}x{sem_split_n}")
    return "+".join(parts) if parts else _fmt_num(course.total_planned_hours)


def export_course_tkb_docx(
    course: CourseInfo,
    sessions: List[ScheduledSession],
    out_path: str,
    shifts: Optional[Dict[str, ShiftDef]] = None,
    signoff: Optional[SignOffConfig] = None,
    legacy_v11_total_formula: bool = False,
) -> str:
    """
    Generate an official 2-page HUP Word TKB (.docx) matching Mẫu 1.1:
      - Page 1: KẾ HOẠCH GIẢNG DẠY (9-col table, fixing Từ ngày | Đến ngày)
      - Page 2: LỊCH GIẢNG DẠY CHI TIẾT (7-col table, Sáng/Chiều columns, borderless signatures)
    Written purely via Python stdlib zipfile + clean OOXML (no python-docx/lxml needed).
    """
    shifts = shifts or {}
    assert signoff is not None
    dean_name = course.dean_name or signoff.dean_name
    gv_khoa_name = course.academic_officer or signoff.academic_officer
    year_str = str(course.year or signoff.year_str or "2026")
    unit_name = signoff.unit_name or "KHOA DƯỢC LÝ - DƯỢC LÂM SÀNG"
    form_code = signoff.form_code or "Mẫu 1.1"

    c_sessions = [s for s in sessions if s.schedule_id == course.schedule_id]
    dates = [s.session_date for s in c_sessions if s.session_date is not None]
    start_d = min(dates) if dates else course.expected_start
    end_d = max(dates) if dates else course.expected_end

    so_to_display = f"{max(1, course.max_groups):02d}"
    lop_display = course.class_name or course.program or ""

    # ------------------------------------------------------------------
    # PAGE 1 ELEMENTS (Total usable width = 11906 - 2880 = 9026 dxa)
    # ------------------------------------------------------------------
    body_parts: List[str] = []

    # Header bar borderless 2-col: TRƯỜNG ĐẠI HỌC DƯỢC HÀ NỘI | Mẫu 1.1
    hdr_cols = [6800, 2226]
    hdr_table = (
        f'<w:tbl><w:tblPr><w:tblW w:w="9026" w:type="dxa"/>{_tbl_borders(False)}</w:tblPr>'
        f'<w:tblGrid><w:gridCol w:w="6800"/><w:gridCol w:w="2226"/></w:tblGrid>'
        f'<w:tr>'
        f'{_cell_xml(_p_xml([("TRƯỜNG ĐẠI HỌC DƯỢC HÀ NỘI", False, False, 24)], align="left", before=0, after=20), 6800, mar_top=0, mar_bot=0, mar_left=0, mar_right=40)}'
        f'{_cell_xml(_p_xml([(form_code, True, False, 24)], align="right", before=0, after=20), 2226, mar_top=0, mar_bot=0, mar_left=40, mar_right=0)}'
        f'</w:tr>'
        f'<w:tr>'
        f'{_cell_xml(_p_xml([(unit_name, True, False, 24, True)], align="left", before=0, after=40), 6800, mar_top=0, mar_bot=0, mar_left=0, mar_right=40)}'
        f'{_cell_xml(_p_xml([("", False, False, 24)], align="right", before=0, after=40), 2226, mar_top=0, mar_bot=0, mar_left=40, mar_right=0)}'
        f'</w:tr>'
        f'</w:tbl>'
    )
    body_parts.append(hdr_table)
    body_parts.append(_p_xml([("KẾ HOẠCH GIẢNG DẠY", True, False, 28)], align="center", before=180, after=140))

    # Metadata block Page 1 (2-col borderless for clean right alignment of Số lượng HV)
    stu_str = str(course.student_count) if course.student_count else ""
    meta_p1 = (
        f'<w:tbl><w:tblPr><w:tblW w:w="9026" w:type="dxa"/>{_tbl_borders(False)}</w:tblPr>'
        f'<w:tblGrid><w:gridCol w:w="5600"/><w:gridCol w:w="3426"/></w:tblGrid>'
        f'<w:tr>'
        f'{_cell_xml(_p_xml([(f"Đối tượng: {lop_display}", False, False, 24)], before=20, after=40), 5600, mar_top=20, mar_bot=20, mar_left=0, mar_right=40)}'
        f'{_cell_xml(_p_xml([(f"Số lượng học viên: {stu_str}", False, False, 24)], align="right", before=20, after=40), 3426, mar_top=20, mar_bot=20, mar_left=40, mar_right=0)}'
        f'</w:tr>'
        f'</w:tbl>'
    )
    body_parts.append(meta_p1)
    body_parts.append(_p_xml([(f"Chuyên ngành: {course.program or 'Dược lý – dược lâm sàng'}", False, False, 24)], before=0, after=40))
    body_parts.append(_p_xml([(f"Số tổ: {so_to_display}", False, False, 24)], before=0, after=120))

    # Page 1 Table: 9 columns summing to 9026 dxa
    p1_widths = [540, 1020, 2346, 560, 560, 560, 1260, 1260, 920]
    p1_grid = "".join(f'<w:gridCol w:w="{w}"/>' for w in p1_widths)

    p1_r0 = (
        "<w:tr><w:trPr><w:tblHeader/><w:cantSplit/></w:trPr>"
        + _cell_xml(_p_xml([("TT", True, False, 22)], align="center", before=20, after=20), p1_widths[0], v_merge="restart", fill="D9E2F3")
        + _cell_xml(_p_xml([("Mã HP", True, False, 22)], align="center", before=20, after=20), p1_widths[1], v_merge="restart", fill="D9E2F3")
        + _cell_xml(_p_xml([("Tên học phần/Môn học", True, False, 22)], align="center", before=20, after=20), p1_widths[2], v_merge="restart", fill="D9E2F3")
        + _cell_xml(_p_xml([("Thời lượng", True, False, 22)], align="center", before=20, after=20), sum(p1_widths[3:6]), grid_span=3, fill="D9E2F3")
        + _cell_xml(_p_xml([("Thời gian", True, False, 22)], align="center", before=20, after=20), sum(p1_widths[6:8]), grid_span=2, fill="D9E2F3")
        + _cell_xml(_p_xml([("Ghi chú", True, False, 22)], align="center", before=20, after=20), p1_widths[8], v_merge="restart", fill="D9E2F3")
        + "</w:tr>"
    )
    # Fix legacy typo: 'Từ ngày' | 'Đến ngày' (not 'Từ ngày' | 'Từ ngày')
    p1_r1 = (
        "<w:tr><w:trPr><w:tblHeader/><w:cantSplit/></w:trPr>"
        + _cell_xml(_p_xml([("", False, False, 20)], before=0, after=0), p1_widths[0], v_merge="continue", fill="D9E2F3")
        + _cell_xml(_p_xml([("", False, False, 20)], before=0, after=0), p1_widths[1], v_merge="continue", fill="D9E2F3")
        + _cell_xml(_p_xml([("", False, False, 20)], before=0, after=0), p1_widths[2], v_merge="continue", fill="D9E2F3")
        + _cell_xml(_p_xml([("LT", True, False, 22)], align="center", before=20, after=20), p1_widths[3], fill="D9E2F3")
        + _cell_xml(_p_xml([("TH", True, False, 22)], align="center", before=20, after=20), p1_widths[4], fill="D9E2F3")
        + _cell_xml(_p_xml([("Ser", True, False, 22)], align="center", before=20, after=20), p1_widths[5], fill="D9E2F3")
        + _cell_xml(_p_xml([("Từ ngày", True, False, 22)], align="center", before=20, after=20), p1_widths[6], fill="D9E2F3")
        + _cell_xml(_p_xml([("Đến ngày", True, False, 22)], align="center", before=20, after=20), p1_widths[7], fill="D9E2F3")
        + _cell_xml(_p_xml([("", False, False, 20)], before=0, after=0), p1_widths[8], v_merge="continue", fill="D9E2F3")
        + "</w:tr>"
    )
    p1_r2 = (
        "<w:tr><w:trPr><w:cantSplit/></w:trPr>"
        + _cell_xml(_p_xml([("1", False, False, 22)], align="center", before=40, after=40), p1_widths[0])
        + _cell_xml(_p_xml([(course.course_code, False, False, 22)], align="center", before=40, after=40), p1_widths[1])
        + _cell_xml(_p_xml([(course.course_name, False, False, 22)], align="left", before=40, after=40), p1_widths[2])
        + _cell_xml(_p_xml([(_fmt_num(float(course.hours_lt or 0.0) + float(getattr(course, "hours_bt", 0.0) or 0.0)), False, False, 22)], align="center", before=40, after=40), p1_widths[3])
        + _cell_xml(_p_xml([(_fmt_num(course.hours_th), False, False, 22)], align="center", before=40, after=40), p1_widths[4])
        + _cell_xml(_p_xml([(_fmt_num(course.hours_sem), False, False, 22)], align="center", before=40, after=40), p1_widths[5])
        + _cell_xml(_p_xml([(_fmt_dmy(start_d), False, False, 22)], align="center", before=40, after=40), p1_widths[6])
        + _cell_xml(_p_xml([(_fmt_dmy(end_d), False, False, 22)], align="center", before=40, after=40), p1_widths[7])
        + _cell_xml(_p_xml([(course.location_city if "địa phương" in course.location_city.lower() else "", False, False, 20)], align="center", before=40, after=40), p1_widths[8])
        + "</w:tr>"
    )
    p1_table = (
        f'<w:tbl><w:tblPr><w:tblW w:w="9026" w:type="dxa"/>{_tbl_borders(True)}</w:tblPr>'
        f'<w:tblGrid>{p1_grid}</w:tblGrid>{p1_r0}{p1_r1}{p1_r2}</w:tbl>'
    )
    body_parts.append(p1_table)
    body_parts.append(_p_xml([("", False, False, 24)], before=120, after=120))

    # Page 1 Borderless 2-col Signature Table
    sig_table_p1 = (
        f'<w:tbl><w:tblPr><w:tblW w:w="9026" w:type="dxa"/>{_tbl_borders(False)}</w:tblPr>'
        f'<w:tblGrid><w:gridCol w:w="4513"/><w:gridCol w:w="4513"/></w:tblGrid>'
        f'<w:tr>'
        + _cell_xml(
            _p_xml([("TRƯỞNG KHOA", True, False, 24)], align="center", before=80, after=40)
            + _p_xml([("(Ký và ghi rõ họ tên)", False, True, 20)], align="center", before=0, after=720)
            + _p_xml([(dean_name, True, False, 24)], align="center", before=0, after=40),
            4513, valign="top"
        )
        + _cell_xml(
            _p_xml([(f"Hà Nội, ngày ..... tháng ..... năm {year_str}", False, True, 22)], align="center", before=0, after=20)
            + _p_xml([("GIÁO VỤ KHOA", True, False, 24)], align="center", before=0, after=40)
            + _p_xml([("(Ký và ghi rõ họ tên)", False, True, 20)], align="center", before=0, after=720)
            + _p_xml([(gv_khoa_name, True, False, 24)], align="center", before=0, after=40),
            4513, valign="top"
        )
        + "</w:tr></w:tbl>"
    )
    body_parts.append(sig_table_p1)

    # ------------------------------------------------------------------
    # PAGE 2: LỊCH GIẢNG DẠY CHI TIẾT
    # ------------------------------------------------------------------
    body_parts.append(_p_xml([("TRƯỜNG ĐẠI HỌC DƯỢC HÀ NỘI", True, False, 24)], align="left", before=0, after=20, page_break_before=True))
    body_parts.append(_p_xml([(unit_name, True, False, 24, True)], align="left", before=0, after=120))
    body_parts.append(_p_xml([("LỊCH GIẢNG DẠY CHI TIẾT", True, False, 28)], align="center", before=60, after=120))

    meta_p2 = (
        f'<w:tbl><w:tblPr><w:tblW w:w="9026" w:type="dxa"/>{_tbl_borders(False)}</w:tblPr>'
        f'<w:tblGrid><w:gridCol w:w="6200"/><w:gridCol w:w="2826"/></w:tblGrid>'
        f'<w:tr>'
        f'{_cell_xml(_p_xml([(f"Lớp: {lop_display}", False, False, 24)], before=10, after=20), 6200, mar_top=10, mar_bot=10, mar_left=0, mar_right=40)}'
        f'{_cell_xml(_p_xml([(f"Số tổ: {max(1, course.max_groups)}", False, False, 24)], align="left", before=10, after=20), 2826, mar_top=10, mar_bot=10, mar_left=40, mar_right=0)}'
        f'</w:tr>'
        f'</w:tbl>'
    )
    body_parts.append(meta_p2)
    body_parts.append(_p_xml([(f"Tên môn học/phần: {course.course_name}", False, False, 24)], before=20, after=20))
    body_parts.append(_p_xml([(f"Mã số: {course.course_code}       Thời lượng (số tc): {_fmt_num(course.credits) if course.credits else chr(32)}", False, False, 24)], before=0, after=120))

    # Page 2 Table: 7 columns summing to 9026 dxa
    p2_widths = [580, 3126, 760, 1980, 960, 810, 810]
    p2_grid = "".join(f'<w:gridCol w:w="{w}"/>' for w in p2_widths)
    p2_hdr = (
        "<w:tr><w:trPr><w:tblHeader/><w:cantSplit/></w:trPr>"
        + _cell_xml(_p_xml([("STT", True, False, 22)], align="center", before=20, after=20), p2_widths[0], fill="D9E2F3")
        + _cell_xml(_p_xml([("Nội dung chi tiết", True, False, 22)], align="center", before=20, after=20), p2_widths[1], fill="D9E2F3")
        + _cell_xml(_p_xml([("Số giờ", True, False, 22)], align="center", before=20, after=20), p2_widths[2], fill="D9E2F3")
        + _cell_xml(_p_xml([("Người chịu trách nhiệm", True, False, 22)], align="center", before=20, after=20), p2_widths[3], fill="D9E2F3")
        + _cell_xml(_p_xml([("Địa điểm", True, False, 22)], align="center", before=20, after=20), p2_widths[4], fill="D9E2F3")
        + _cell_xml(_p_xml([("Sáng", True, False, 22)], align="center", before=20, after=20), p2_widths[5], fill="D9E2F3")
        + _cell_xml(_p_xml([("Chiều", True, False, 22)], align="center", before=20, after=20), p2_widths[6], fill="D9E2F3")
        + "</w:tr>"
    )

    # Sort sessions chronologically or by STT cleanly, grouping split-group rows with the same (stt, date, shift)
    grouped_rows: List[List[ScheduledSession]] = []
    bucket_map: Dict[tuple, int] = {}
    sorted_sess = sorted(
        c_sessions,
        key=lambda s: (s.stt, s.session_date or date.max, s.group_label),
    )
    for s in sorted_sess:
        key = (s.stt, s.content, s.session_date, s.shift)
        if key in bucket_map:
            grouped_rows[bucket_map[key]].append(s)
        else:
            bucket_map[key] = len(grouped_rows)
            grouped_rows.append([s])

    p2_data_rows = []
    for grp in grouped_rows:
        rep = grp[0]
        sh_norm = rep.shift
        sdef = shifts.get(sh_norm)
        dm = _fmt_dm(rep.session_date)
        sang_txt = ""
        chieu_txt = ""
        if dm and sdef:
            suf = f" {sdef.word_suffix}".rstrip()
            cell_date_txt = f"{dm}{suf}" if suf else dm
            if sdef.word_col.upper() == "S":
                sang_txt = cell_date_txt
            else:
                chieu_txt = cell_date_txt
        elif dm:
            if sh_norm == "Sáng":
                sang_txt = dm
            else:
                chieu_txt = f"{dm} ({sh_norm})" if sh_norm not in ("", "Chiều") else dm

        if len(grp) == 1:
            g0 = grp[0]
            gv_txt = g0.lecturer
            if g0.group_label not in ("", "Chung") and not g0.group_label.lower().startswith("phần"):
                gv_txt = f"Tổ {g0.group_label}: {g0.lecturer}"
            elif g0.group_label.lower().startswith("phần"):
                gv_txt = f"{g0.lecturer} ({g0.group_label})"
            row_xml = (
                "<w:tr><w:trPr><w:cantSplit/></w:trPr>"
                + _cell_xml(_p_xml([(str(g0.stt), False, False, 20)], align="center", before=20, after=20), p2_widths[0])
                + _cell_xml(_multiline_ps(g0.content, align="left", sz=20), p2_widths[1])
                + _cell_xml(_p_xml([(_fmt_num(g0.hours), False, False, 20)], align="center", before=20, after=20), p2_widths[2])
                + _cell_xml(_multiline_ps(gv_txt, align="left", sz=20), p2_widths[3])
                + _cell_xml(_p_xml([(g0.room, False, False, 20)], align="center", before=20, after=20), p2_widths[4])
                + _cell_xml(_p_xml([(sang_txt, False, False, 20)], align="center", before=20, after=20), p2_widths[5])
                + _cell_xml(_p_xml([(chieu_txt, False, False, 20)], align="center", before=20, after=20), p2_widths[6])
                + "</w:tr>"
            )
            p2_data_rows.append(row_xml)
        else:
            # Multi-group rows: merge STT, Nội dung, Số giờ, Sáng, Chiều vertically across the groups!
            for g_i, g_item in enumerate(grp):
                vm = "restart" if g_i == 0 else "continue"
                if g_item.group_label.lower().startswith("phần"):
                    gv_txt = f"{g_item.lecturer} ({g_item.group_label})"
                    hrs_cell_txt = _fmt_num(g_item.hours)
                    vm_hrs = None
                else:
                    gv_txt = f"Tổ {g_item.group_label}: {g_item.lecturer}"
                    hrs_cell_txt = _fmt_num(rep.hours) if g_i == 0 else ""
                    vm_hrs = vm
                row_xml = (
                    "<w:tr><w:trPr><w:cantSplit/></w:trPr>"
                    + _cell_xml(_p_xml([(str(rep.stt) if g_i == 0 else "", False, False, 20)], align="center", before=20, after=20), p2_widths[0], v_merge=vm)
                    + _cell_xml(_multiline_ps(rep.content if g_i == 0 else "", align="left", sz=20), p2_widths[1], v_merge=vm)
                    + _cell_xml(_p_xml([(hrs_cell_txt, False, False, 20)], align="center", before=20, after=20), p2_widths[2], v_merge=vm_hrs)
                    + _cell_xml(_multiline_ps(gv_txt, align="left", sz=20), p2_widths[3])
                    + _cell_xml(_p_xml([(g_item.room, False, False, 20)], align="center", before=20, after=20), p2_widths[4])
                    + _cell_xml(_p_xml([(sang_txt if g_i == 0 else "", False, False, 20)], align="center", before=20, after=20), p2_widths[5], v_merge=vm)
                    + _cell_xml(_p_xml([(chieu_txt if g_i == 0 else "", False, False, 20)], align="center", before=20, after=20), p2_widths[6], v_merge=vm)
                    + "</w:tr>"
                )
                p2_data_rows.append(row_xml)

    total_str = _compute_total_formula_str(course, c_sessions, legacy_v11_total_formula=legacy_v11_total_formula)
    p2_total = (
        "<w:tr><w:trPr><w:cantSplit/></w:trPr>"
        + _cell_xml(_p_xml([("", False, False, 20)], before=20, after=20), p2_widths[0], fill="F2F2F2")
        + _cell_xml(_p_xml([("Tổng cộng", True, False, 20)], align="center", before=20, after=20), p2_widths[1], fill="F2F2F2")
        + _cell_xml(_p_xml([(total_str, True, False, 20)], align="center", before=20, after=20), p2_widths[2], fill="F2F2F2")
        + _cell_xml(_p_xml([("", False, False, 20)], before=20, after=20), p2_widths[3], fill="F2F2F2")
        + _cell_xml(_p_xml([("", False, False, 20)], before=20, after=20), p2_widths[4], fill="F2F2F2")
        + _cell_xml(_p_xml([("", False, False, 20)], before=20, after=20), p2_widths[5], fill="F2F2F2")
        + _cell_xml(_p_xml([("", False, False, 20)], before=20, after=20), p2_widths[6], fill="F2F2F2")
        + "</w:tr>"
    )
    p2_table = (
        f'<w:tbl><w:tblPr><w:tblW w:w="9026" w:type="dxa"/>{_tbl_borders(True)}</w:tblPr>'
        f'<w:tblGrid>{p2_grid}</w:tblGrid>{p2_hdr}{"".join(p2_data_rows)}{p2_total}</w:tbl>'
    )
    body_parts.append(p2_table)

    # Note line (avoiding duplicate "Lưu ý:")
    gn = (course.general_note or "").strip()
    if gn:
        # Remove example tag if any
        gn_clean = re.sub(r"\[VÍ DỤ MẪU[^\]]*\]\s*", "", gn, flags=re.IGNORECASE).strip()
        if gn_clean:
            note_txt = f"({gn_clean})" if gn_clean.lower().startswith("lưu ý") else f"(Lưu ý: {gn_clean})"
            body_parts.append(_p_xml([(note_txt, False, True, 20)], align="left", before=100, after=80))

    # Page 2 Signature Table (straight aligned, no broken spacing!)
    sig_table_p2 = (
        f'<w:tbl><w:tblPr><w:tblW w:w="9026" w:type="dxa"/>{_tbl_borders(False)}</w:tblPr>'
        f'<w:tblGrid><w:gridCol w:w="4513"/><w:gridCol w:w="4513"/></w:tblGrid>'
        f'<w:tr>'
        + _cell_xml(
            _p_xml([("", False, False, 22)], before=60, after=20)
            + _p_xml([("Trưởng Khoa", True, False, 24)], align="center", before=0, after=40)
            + _p_xml([("(Ký và ghi rõ họ tên)", False, True, 20)], align="center", before=0, after=680)
            + _p_xml([(dean_name, True, False, 24)], align="center", before=0, after=40),
            4513, valign="top"
        )
        + _cell_xml(
            _p_xml([(f"Hà Nội, ngày ..... tháng ..... năm {year_str}", False, True, 22)], align="center", before=60, after=20)
            + _p_xml([("Giáo vụ Khoa", True, False, 24)], align="center", before=0, after=40)
            + _p_xml([("(Ký và ghi rõ họ tên)", False, True, 20)], align="center", before=0, after=680)
            + _p_xml([(gv_khoa_name, True, False, 24)], align="center", before=0, after=40),
            4513, valign="top"
        )
        + "</w:tr></w:tbl>"
    )
    body_parts.append(sig_table_p2)

    sect_pr = (
        '<w:sectPr>'
        '<w:pgSz w:w="11906" w:h="16838"/>'
        '<w:pgMar w:top="1440" w:right="1440" w:bottom="1440" w:left="1440" w:header="708" w:footer="708" w:gutter="0"/>'
        '</w:sectPr>'
    )

    document_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        f'<w:body>{"".join(body_parts)}{sect_pr}</w:body>'
        '</w:document>'
    )

    content_types_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-officedocument.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
        '<Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>'
        '</Types>'
    )

    rels_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
        '</Relationships>'
    )

    doc_rels_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
        '</Relationships>'
    )

    styles_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:styles xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        '<w:docDefaults><w:rPrDefault><w:rPr>'
        '<w:rFonts w:ascii="Times New Roman" w:eastAsia="Times New Roman" w:hAnsi="Times New Roman" w:cs="Times New Roman"/>'
        '<w:sz w:val="24"/><w:szCs w:val="24"/>'
        '</w:rPr></w:rPrDefault><w:pPrDefault><w:pPr>'
        '<w:spacing w:after="60" w:line="240" w:lineRule="auto"/>'
        '</w:pPr></w:pPrDefault></w:docDefaults>'
        '<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/></w:style>'
        '<w:style w:type="table" w:default="1" w:styleId="TableNormal"><w:name w:val="Normal Table"/></w:style>'
        '</w:styles>'
    )

    with zipfile.ZipFile(out_path, "w", zipfile.ZIP_DEFLATED) as zout:
        zout.writestr("[Content_Types].xml", content_types_xml.encode("utf-8"))
        zout.writestr("_rels/.rels", rels_xml.encode("utf-8"))
        zout.writestr("word/_rels/document.xml.rels", doc_rels_xml.encode("utf-8"))
        zout.writestr("word/styles.xml", styles_xml.encode("utf-8"))
        zout.writestr("word/document.xml", document_xml.encode("utf-8"))

    return out_path


def form_bytes(rows,plan,version,dean="",officer="",program="Dược lý – dược lâm sàng"):
    from types import SimpleNamespace as Obj
    from io import BytesIO
    from docx import Document
    from docx.oxml.ns import qn
    from collections import defaultdict
    groups=defaultdict(list)
    for r in rows:groups[r.schedule_id].append(r)
    result=None
    for code,part in sorted(groups.items()):
        info=(plan or {}).get("courses",{}).get(code,{})
        titles=info.get("titles",{})
        lessons=[Obj(**r._asdict(),hour_type=r.kind,content=titles.get(str(r.stt)) or f"Bài {r.stt} · {r.kind}") for r in part]
        def hours(kind):
            return sum({r.stt:r.hours for r in part if r.kind==kind}.values())
        first=part[0]
        course=Obj(schedule_id=code,class_name=first.cohort,course_name=first.subject,
            course_code=info.get("subject_code") or code,program=program,
            year=min(r.session_date for r in part).year,credits=info.get("credits",0),
            student_count=info.get("size"),location_city=info.get("location",""),
            so_to_th=info.get("th",1),so_to_sem=info.get("sem",1),
            max_groups=max(info.get("th",1),info.get("sem",1),len({r.group_label for r in part if r.group_label!="Chung"})),
            hours_lt=hours("LT"),hours_th=hours("TH"),hours_sem=hours("Seminar"),
            total_planned_hours=sum(r.hours for r in part),general_note="",dean_name=dean,academic_officer=officer)
        sign=Obj(dean_name=dean,academic_officer=officer,unit_name="",form_code="Mẫu 1.1")
        stream=BytesIO()
        export_course_tkb_docx(course,lessons,stream,signoff=sign)
        doc=Document(stream)
        if result is None:result=doc
        else:
            result.add_page_break()
            for child in list(doc._element.body):
                if child.tag!=qn("w:sectPr"):result._element.body.insert_element_before(child,"w:sectPr")
    result.core_properties.title=version
    from docx.shared import Pt
    footer=result.sections[0].footer.paragraphs[0]
    footer.add_run("TEST · "+version+" · Dự thảo").font.size=Pt(8)
    out=BytesIO()
    result.save(out)
    return out.getvalue()

def supplement(rows,raw):
    from terms import inspect_excel
    other,plan=inspect_excel(raw)
    def keys(seq):return sorted((x.schedule_id,x.subject,x.cohort,x.stt,x.group_label,x.kind,x.hours) for x in seq)
    if not plan or keys(other)!=keys(rows):raise ValueError
    return plan
