"""Bounded joint search over the synthetic TEST timetable. No external writes."""
from availability import options,busy_at,label
from changes import identity,problems,describe
from synthetic import SHIFTS

PROFILES=("Gần ngày gốc","Ít đổi ca","Ít lùi lịch")


def metrics(plan):
    days=[(new.session_date-old.session_date).days for old,new in plan]
    return sum(map(abs,days)),sum(old.shift!=new.shift for old,new in plan),sum(max(0,d) for d in days)


def validate(rows,plan,blocks,locks,policy=None):
    keys={identity(old) for old,_ in plan}
    if not plan or len(keys)!=len(plan) or any(old not in rows for old,_ in plan):
        return ["Lịch gốc đã thay đổi. Hãy tính lại."]
    fixed=[r for r in rows if identity(r) not in keys]
    for old,new in plan:
        if new not in (old._replace(session_date=new.session_date,shift=new.shift),old._replace(lecturer=new.lecturer)):
            return ["Phương án thay đổi trường không được phép."]
        errors=problems(fixed+[old],old,new,blocks,locks,policy)
        if errors:
            return errors
        fixed.append(new)
    return []


def search(domains,profile,limit=30000,policy=None):
    order=sorted(domains,key=lambda r:len(domains[r]))
    if not order or any(not domains[r] for r in order):
        return (),False
    def score(pair):
        values=metrics([pair])
        return (values[profile],*values)
    def add(a,b):
        return tuple(x+y for x,y in zip(a,b))
    choices=[sorted([(score((r,v)),v) for v in domains[r]],key=lambda x:x[0]) for r in order]
    tail=[(0,0,0,0)]*(len(order)+1)
    for i in reversed(range(len(order))):
        tail[i]=add(choices[i][0][0],tail[i+1])
    best=None
    winner=()
    trial=[]
    visits=0
    def visit(i,cost):
        nonlocal best,winner,visits
        if i==len(order):
            best,winner=cost,tuple(trial)
            return
        old=order[i]
        for price,new in choices[i]:
            if visits>=limit:
                return
            visits+=1
            total=add(cost,price)
            if best is not None and add(total,tail[i+1])>=best:
                break
            same_day=[v for _,v in trial if v.session_date==new.session_date or (policy and v.schedule_id==new.schedule_id)]
            if same_day and problems(same_day+[old],old,new,policy=policy):
                continue
            trial.append((old,new))
            visit(i+1,total)
            trial.pop()
    visit(0,(0,0,0,0))
    return winner,visits>=limit


def proposals(rows,selected,blocks,locks,radius,same,weekend,policy=None):
    keys={identity(r) for r in selected}
    fixed=[r for r in rows if identity(r) not in keys]
    domains={r:options(fixed+[r],r,blocks,locks,radius,same,weekend,policy) for r in selected}
    missing=[label(r) for r in selected if not domains[r]]
    if missing:
        return {},missing,False
    plans={}
    partial=False
    for i,name in enumerate(PROFILES):
        plan,limited=search(domains,i,policy=policy)
        partial|=limited
        if plan and not validate(rows,plan,blocks,locks,policy):
            plans[name]=plan
    return plans,[],partial


def show(rows,impacted):
    import streamlit as st
    ss=st.session_state
    st.subheader("Xếp lại hàng loạt")
    unlocked=[r for r in impacted if identity(r) not in ss.locks]
    if len(unlocked)<len(impacted):
        st.warning(f"{len(impacted)-len(unlocked)} buổi đã khóa sẽ giữ nguyên và vẫn trùng lịch bận.")
    if not unlocked:
        st.info("Không còn buổi nào có thể di chuyển.")
        return
    by_id={identity(r):r for r in unlocked}
    selected=st.multiselect("Buổi cần xử lý",list(by_id),default=list(by_id),format_func=lambda k:label(by_id[k]))
    radius=st.select_slider("Khoảng tìm mỗi phía (ngày)",options=[3,7,14,30],value=14)
    same=st.checkbox("Chỉ dùng ca gốc")
    weekend=st.checkbox("Cho phép cuối tuần")
    st.caption("Giữ giảng viên, phòng và các buổi ngoài nhóm. Áp dụng quy tắc chặn duyệt đã lưu.")
    marker=(tuple(rows),frozenset(ss.busy),frozenset(ss.locks),tuple(selected),radius,same,weekend,repr(ss.policy))
    if ss.get("batch_marker")!=marker:
        ss.pop("batch_result",None)
    if st.button("So sánh 3 phương án",type="primary",disabled=not selected):
        with st.spinner("Đang kiểm tra các ca thay thế…"):
            ss.batch_result=proposals(rows,[by_id[k] for k in selected],ss.busy,ss.locks,radius,same,weekend,ss.policy)
            ss.batch_marker=marker
    if not ss.get("batch_result"):
        return
    plans,missing,limited=ss.batch_result
    if limited:
        st.warning("Đã tới giới hạn tìm kiếm. Kết quả chưa bảo đảm tối ưu.")
    if missing:
        st.error("Không có ca phù hợp cho các buổi sau. Lịch chưa thay đổi.")
        for item in missing:
            st.write(item)
        return
    if not plans:
        st.warning("Chưa tìm được cách xếp toàn bộ nhóm. Thử tăng khoảng ngày hoặc chọn nhóm nhỏ hơn.")
        return
    def report(name,plan):
        d,c,p=metrics(plan)
        return {"Ưu tiên":name,"Tổng ngày dịch":d,"Số đổi ca":c,"Tổng ngày lùi":p}
    st.dataframe([report(k,v) for k,v in plans.items()],hide_index=True,width="stretch")
    st.caption("Tổng ngày dịch cộng khoảng cách tuyệt đối từng buổi. Ngày lùi chỉ tính buổi chuyển muộn hơn.")
    if len(set(plans.values()))<len(plans):
        st.info(f"{len(plans)} tiêu chí cho {len(set(plans.values()))} lịch khác nhau.")
    choice=st.radio("Chọn phương án",list(plans))
    plan=plans[choice]
    from rules import preview
    preview(rows,plan,ss.policy)
    for old,new in plan:
        st.write(f"**{old.schedule_id} · Bài {old.stt} · Tổ {old.group_label}**")
        st.write(f"{old.session_date:%d/%m} · {old.shift} → {describe(new)}")
    st.caption(f"Sau khi duyệt còn {len(impacted)-len(plan)} buổi trùng lịch bận. Chỉ áp dụng trong phiên TEST.")
    if st.button(f"Duyệt nhóm {len(plan)} buổi",type="primary"):
        errors=validate(rows,plan,ss.busy,ss.locks,ss.policy)
        if errors or ss.get("calendar_draft"):
            st.error("Dữ liệu đã thay đổi. Kiểm tra lại trước khi duyệt.")
            return
        ss.changes=ss.changes+list(plan)
        ss.batch_sizes[len(ss.changes)]=len(plan)
        ss.pop("batch_result",None)
        ss.edit_notice=f"Đã xếp lại {len(plan)} buổi trong phiên TEST."
        st.rerun()
