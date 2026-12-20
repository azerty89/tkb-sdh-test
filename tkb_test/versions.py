"""Portable snapshots of the public TEST fixture and its scheduling settings only."""
from datetime import date
from hashlib import sha256
import json
import streamlit as st
from changes import FIRST,LAST,identity,apply_history
from synthetic import SHIFTS,schedule
from rules import STOP,WARN,OFF
from availability import ALL

MAX=500000


class NamedRows(list):
    """Display labels in memory, stable identifiers in saved snapshots."""


def named_rows(rows, directory):
    staff, rooms, courses = (directory[k] for k in ("staff","rooms","courses"))
    labels = dict(staff, **rooms)
    result = NamedRows()
    result.source = stamp(rows)
    result.labels = labels
    result.codes = {v:k for k,v in labels.items()}
    require(len(result.codes)==len(labels))
    # Workbook: shared lessons use the large room. For lesson 8 the
    # first group uses the large room, while group 2 retains the small one.
    large_room = {("TEST-23",12,"Chung"), ("TEST-24",1,"Chung"),
                  ("TEST-24",2,"Chung"), ("TEST-24",8,"1")}
    for r in rows:
        room = "P11" if r.room == "P04" and identity(r) in large_room else r.room
        subject, cohort = courses[r.schedule_id]
        result.append(r._replace(lecturer=staff[r.lecturer],room=rooms[room],
                                 subject=subject,cohort=cohort))
    return result


def stamp(rows):
    if isinstance(rows,NamedRows):
        return rows.source
    return sha256(repr(rows).encode()).hexdigest()[:16]


def encode(base,history,sizes,busy,locks,policy):
    codes=getattr(base,"codes",{})
    def code(value): return codes.get(value,value)
    edits=[[*identity(old),new.session_date.isoformat(),new.shift,code(new.lecturer)] for old,new in history]
    return json.dumps(["TEST-SDH-1",stamp(base),edits,sorted(sizes.items()),
        sorted((code(t),d.isoformat(),s) for t,d,s in busy),sorted(locks),
        [(k,a,b,d.isoformat() if d else None) for k,(a,b,d) in sorted(policy["courses"].items())],
        sorted((code(a),code(b),n,l) for (a,b),(n,l) in policy["routes"].items())],
        ensure_ascii=False,separators=(",",":"))


def require(ok):
    if not ok:
        raise ValueError("Dữ liệu TEST không hợp lệ")


def day(s):
    d=date.fromisoformat(s)
    require(FIRST<=d<=LAST)
    return d


def decode(raw,base):
    require(isinstance(raw,(bytes,str)) and len(raw)<=MAX)
    obj=json.loads(raw)
    require(type(obj) is list and len(obj)==8 and all(type(v) is list for v in obj[2:]))
    version,source,edits,batches,blocks,keys,courses,routes=obj
    require(version=="TEST-SDH-1" and source==stamp(base) and len(edits)<=5000)
    if isinstance(base,NamedRows):
        edits=[(k,n,g,d,s,base.labels[t]) for k,n,g,d,s,t in edits]
        blocks=[(base.labels[t],d,s) for t,d,s in blocks]
        routes=[(base.labels[a],base.labels[b],n,l) for a,b,n,l in routes]
    index={identity(r):r for r in base}
    teachers={r.lecturer for r in base}
    rooms={r.room for r in base}
    codes={r.schedule_id for r in base}
    locks=set()
    for k in keys:
        require(type(k) is list and len(k)==3 and type(k[1]) is int and tuple(k) in index)
        locks.add(tuple(k))
    busy=set()
    for t,d,s in blocks:
        require(t in teachers and (s==ALL or s in SHIFTS))
        busy.add((t,day(d),s))
    policy={"courses":{},"routes":{}}
    for k,o,m,d in courses:
        require(k in codes and o in (STOP,WARN,OFF) and m in (STOP,WARN,OFF) and (m==OFF)==(d is None))
        policy["courses"][k]=(o,m,day(d) if d is not None else None)
    for a,b,n,l in routes:
        require(a in rooms and b in rooms and a!=b and type(n) is int and 0<=n<=1440 and l in (STOP,WARN))
        policy["routes"][a,b]=(n,l)
    sizes={}
    last=0
    for end,count in batches:
        require(type(end) is int and type(count) is int and 0<count<=len(base) and last<=end-count and end<=len(edits))
        sizes[end]=count
        last=end
    history=[]
    starts={end-count:count for end,count in sizes.items()}
    from batch import validate
    while len(history)<len(edits):
        i=len(history)
        group=[]
        for code,num,tag,d,s,t in edits[i:i+starts.get(i,1)]:
            require(type(num) is int and t in teachers and s in SHIFTS)
            old=index[code,num,tag]
            new=old._replace(session_date=day(d),shift=s,lecturer=t)
            group.append((old,new))
        require(not validate(list(index.values()),group,(),()))
        for old,new in group:
            index[identity(old)]=new
        history.extend(group)
    return dict(changes=history,batch_sizes=sizes,busy=busy,locks=locks,policy=policy)


storage=st.components.v2.component("sdh_history",html='<div></div>',js="""
export default function(component) {
 const {data,parentElement,setTriggerValue}=component;
 const root=parentElement.querySelector('div');
 root.replaceChildren();
 const key='sdh-test-v1-versions';
 const msg=(text)=>{const p=document.createElement('div');p.textContent=text;
 p.style.cssText='font:14px sans-serif;margin:5px 0';root.appendChild(p)};
 try {
  let versions=JSON.parse(localStorage.getItem(key)||'[]');
  if (!Array.isArray(versions)) throw Error();
  if (data.write && versions[0]?.id!==data.id) {
    versions.unshift({id:data.id,when:new Date().toLocaleString('vi-VN'),body:data.body,count:data.count});
    versions=versions.slice(0,10);
    localStorage.setItem(key,JSON.stringify(versions));
  }
  if(data.list){
   if(!versions.length) msg('Trình duyệt này chưa có bản lưu.');
   for (const v of versions){
    const btn=document.createElement('button');
    btn.textContent=v.when+' · '+v.count+' lượt sửa · Xem trước';
    btn.style.cssText='display:block;width:100%;padding:11px;margin:6px 0;color:#0d4653;background:#e8f5f3;border:1px solid #a6d2ca;border-radius:9px;cursor:pointer';
    btn.onclick=()=>setTriggerValue('pick',v.body);
    root.appendChild(btn);
   }
  } else msg('Máy này · '+versions.length+'/10 bản lưu TEST');
 } catch(err) {msg('Không lưu được trên máy này. Hãy tải bản sao JSON.');}
}
""")


def current(base,ss):
    return encode(base,ss.changes,ss.batch_sizes,ss.busy,ss.locks,ss.policy)


def autosave(base):
    ss=st.session_state
    raw=current(base,ss)
    if "save_baseline" not in ss:
        ss.save_baseline=raw
    if raw!=ss.save_baseline:
        ss.save_baseline=raw
        ss.save_token=sha256(raw.encode()).hexdigest()
    enabled=st.checkbox("Tự lưu lịch TEST trên máy này",value=True,key="auto_history")
    if len(raw.encode())>MAX or len(ss.changes)>5000:
        st.warning("Quá giới hạn phiên bản. Hãy xuất Excel.")
        return
    storage(data=dict(write=enabled and bool(ss.get("save_token")),id=ss.get("save_token"),
                      count=len(ss.changes),body=raw,list=False),key="auto_store")


def show(base,rows):
    ss=st.session_state
    st.title("Phiên bản lịch")
    st.caption("10 bản gần nhất trên trình duyệt này. Người dùng chung trình duyệt có thể xem dữ liệu TEST. Xóa dữ liệu web có thể làm mất các bản lưu.")
    st.write("Gồm lịch đã duyệt, lịch bận, khóa buổi và quy tắc. Không gồm bản nháp, email, mật khẩu hay công việc cá nhân.")
    if "restore_notice" in ss:
        st.success(ss.pop("restore_notice"))
    raw=current(base,ss)
    if len(raw.encode())<=MAX and len(ss.changes)<=5000:
        st.download_button("Tải bản sao JSON",raw.encode(),"lich_TEST_"+sha256(raw.encode()).hexdigest()[:8]+".json",
                           "application/json",on_click="ignore")
    st.subheader("Bản lưu trên máy")
    picked=storage(data={"list":True},key="history_list",on_pick_change=lambda:None)
    if picked.pick:
        ss.restore_input=picked.pick
    uploaded=st.file_uploader("Hoặc chọn tệp sao lưu TEST",type=["json"],max_upload_size=1)
    if uploaded and st.button("Xem trước tệp"):
        ss.restore_input=uploaded.getvalue()
    if st.button("Xem trước lịch gốc"):
        ss.restore_input=encode(base,[],{},set(),set(),{"courses":{},"routes":{}})
    if st.button("Xem bản trước khôi phục",disabled="prior_restore" not in ss):
        ss.restore_input=ss.prior_restore
    if "restore_input" not in ss:
        return
    try:
        state=decode(ss.restore_input,base)
    except (ValueError,KeyError,TypeError,RecursionError,IndexError,OverflowError):
        st.error("Tệp lỗi hoặc khác bộ lịch gốc. Phiên hiện tại giữ nguyên.")
        return
    restored=apply_history(base,state["changes"])
    before={identity(r):r for r in rows}
    diff=[r for r in restored if before[identity(r)]!=r]
    from changes import describe
    st.subheader("Đối chiếu trước khi thay phiên hiện tại")
    st.write(f"{len(diff)} dòng lịch khác · {len(state['busy'])} lịch bận · {len(state['locks'])} buổi khóa · "
             f"{len(state['policy']['courses'])} quy tắc học phần · {len(state['policy']['routes'])} tuyến")
    if diff:
        st.dataframe([{"Mã":r.schedule_id,"Bài":r.stt,"Tổ":r.group_label,
                        "Hiện tại":describe(before[identity(r)]),"Bản lưu":describe(r)} for r in diff],
                     hide_index=True,width="stretch")
    if ss.get("calendar_draft"):
        st.warning("Hãy xử lý bản nháp trước khi khôi phục.")
        return
    if st.button("Khôi phục bản đã xem",type="primary"):
        ss.prior_restore=raw
        ss.update(state)
        for k in ("batch_result","batch_marker","reset_edit","restore_input","edit_notice","import_notice"):
            ss.pop(k,None)
        ss.import_version=ss.get("import_version",0)+1
        ss.restore_notice="Đã khôi phục. Có thể quay lại bản trước trong phiên này."
        st.rerun()
