"""Manual, TEST-only JSON handoff. Only codes from this session are accepted."""
import json
import copy
import re
try:
    from . import mail_sim
except ImportError:
    import mail_sim


def export(state, run_id):
    return json.dumps({"mode":"TEST","run":run_id,"items":[
        {"code":key,"status":t["status"],"due":t["due"],"reminders":t["reminders"]}
        for key,t in state["tasks"].items()]},ensure_ascii=False)


def apply(state, run_id, raw, clock):
    if len(raw)>32768:
        raise ValueError
    obj=json.loads(raw)
    if not isinstance(obj,dict) or set(obj)!={"mode","run","responses"} or obj["mode"]!="TEST" or obj["run"]!=run_id:
        raise ValueError
    rows=obj["responses"]
    if not isinstance(rows,list) or not 1<=len(rows)<=32:
        raise ValueError
    new=copy.deepcopy(state)
    seen=new.setdefault("seen",[])
    count=0
    for row in rows:
        if not isinstance(row,dict) or set(row)!={"code","kind","id"}:
            raise ValueError
        code,kind,uid=row["code"],row["kind"],row["id"]
        if not all(isinstance(v,str) for v in (code,kind,uid)) or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}",uid):
            raise ValueError
        if code not in new["tasks"] or kind not in ("complete","incomplete","auto","bounce"):
            raise ValueError
        if uid in seen:
            continue
        if new["tasks"][code]["status"] not in ("sent","revision"):
            raise ValueError
        mail_sim.reply(new,code,kind,clock)
        count+=1
        seen.append(uid)
    return new,count
