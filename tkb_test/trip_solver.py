"""Cross-course travel planning. Dates refer to teaching days, not tickets."""
from collections import Counter,defaultdict
from datetime import date,timedelta
from itertools import combinations
from intake import options,overlaps
from synthetic import SHIFTS

MODES=("Tiến độ","Gom chuyến","Cân bằng")
def limits(plan):
    policy=(plan or {}).get("travel_limits",{})
    return dict(cap=policy.get("cap",2),minutes=policy.get("minutes",480),
                routes={(a,b):n for a,b,n in policy.get("routes",[])})

def save_limits(cfg):
    return dict(cap=cfg["cap"],minutes=cfg["minutes"],
                routes=[[a,b,n] for (a,b),n in sorted(cfg["routes"].items())])

def staff_issues(rows,plan):
    cfg=limits(plan)
    by_day=defaultdict(list)
    staff=defaultdict(list)
    for x in ordered(rows):
        person=" ".join(x.lecturer.split()).casefold()
        day=by_day[person,x.session_date]
        day.append(x)
        if len(day)==cfg["cap"]+1:
            yield ("Quá ca/ngày",x,day[0])
        for y in reversed(staff[person]):
            if (x.session_date-y.session_date).days>3:break
            if x.session_date==y.session_date and overlaps(x.shift,y.shift):
                yield ("Trùng giờ",x,y)
            elif plan and missing_time(plan,cfg,x,y):
                yield ("Thiếu giờ đi đường",x,y)
        staff[person].append(x)

def key(x):return x.schedule_id,x.stt,x.group_label
def stamp(x):return x.session_date.toordinal()*1440+SHIFTS[x.shift][0]
def end(x):return x.session_date.toordinal()*1440+SHIFTS[x.shift][1]
def ordered(rows):return sorted(rows,key=lambda x:(stamp(x),key(x)))
def city(plan,x):return plan["courses"][x.schedule_id]["location"]
def ident(x):return f"{x.stt}/{x.group_label}"

def assignment(plan,x):
    return plan.get("assignments",{}).get(x.schedule_id,{}).get(ident(x))

def pool(plan,x):
    item=assignment(plan,x)
    if item:
        return [item["main"]] if item["locked"] else list(dict.fromkeys([item["main"],*item["others"]]))
    return plan.get("pools",{}).get(x.schedule_id,{}).get(str(x.stt),[x.lecturer])

def flexible(plan,x):
    return x.stt in plan["courses"][x.schedule_id].get("flex",[])

def allowed_load(plan,x,part):
    cap=plan["courses"][x.schedule_id].get("class_cap",5)
    return len({z.shift for z in [*part,x] if z.cohort.casefold()==x.cohort.casefold()})<=cap
def gap(cfg,a,b):
    return 0 if a==b else cfg["routes"].get(tuple(sorted((a,b))),cfg["minutes"])
def missing_time(plan,cfg,x,y):
    return max(stamp(y)-end(x),stamp(x)-end(y))<gap(cfg,city(plan,x),city(plan,y))
def free(plan,x):
    d=x.session_date.isoformat()
    for code,exam in plan.get("_exams",{}).items():
        if code==x.schedule_id and d>=exam["day"]:return False
        if d==exam["day"] and overlaps(exam["shift"],x.shift) and (
            x.room==exam["room"] or x.lecturer==exam["watch"] or x.cohort==exam["cohort"]):return False
    return not any(a<=d<=b and (who.startswith("Tất cả") or who==x.lecturer) and (ca not in SHIFTS or overlaps(ca,x.shift)) for a,b,who,ca in plan.get("blocked",[]))
def slots(plan,x,d):
    c=plan["courses"][x.schedule_id]
    if d.isoformat()<c["start"] or d.weekday()==6:return []
    if d.weekday() not in c.get("days",range(6)):return []
    if c.get("strict") and d.isoformat()>c["end"]:return []
    rule=c["sat"] if d.weekday()==5 else c["weekday"]
    return options(rule) if rule else []
def late(plan,x):return x.session_date.isoformat()>plan["courses"][x.schedule_id]["end"]
def room_or_class(x,y):
    return (x.room.casefold()==y.room.casefold() or
            (x.cohort.casefold()==y.cohort.casefold() and (x.schedule_id,x.stt)!=(y.schedule_id,y.stt)))
def validate(rows,plan,cfg,original,locked,ignore_fixed=False):
    bad=Counter()
    before={key(x):x for x in original}
    if len(before)!=len(rows) or set(before)!={key(x) for x in rows}:return {"Mất hoặc trùng bài":1}
    daily=defaultdict(list)
    staff=defaultdict(list)
    bycourse=defaultdict(lambda:defaultdict(list))
    for x in rows:
        old=before[key(x)]
        if key(x) in locked and old!=x:bad["Đổi buổi khóa"]+=1
        if x._replace(session_date=old.session_date,shift=old.shift,lecturer=old.lecturer)!=old:bad["Sai nội dung"]+=1
        fixed=ignore_fixed and key(x) in locked
        if not fixed and (x.lecturer not in pool(plan,x) or (not cfg["sub"] and old.lecturer!=x.lecturer)):bad["Sai phân công"]+=1
        if not fixed and (x.shift not in slots(plan,x,x.session_date) or not free(plan,x)):bad["Lịch bận hoặc ca cấm"]+=1
        for y in daily[x.session_date]:
            if overlaps(x.shift,y.shift) and room_or_class(x,y):bad["Trùng phòng hoặc lớp"]+=1
        daily[x.session_date].append(x)
        staff[x.lecturer].append(x)
        if not flexible(plan,x):bycourse[x.schedule_id][x.stt].append(x)
    for day in daily.values():
        for x in day:
            if not (ignore_fixed and key(x) in locked) and not allowed_load(plan,x,day):bad["Quá ca của lớp"]+=1
    for group in bycourse.values():
        prev=0
        for n in sorted(group):
            if min(map(stamp,group[n]))<prev:bad["Thứ tự bài"]+=1
            prev=max(map(end,group[n]))
    for part in staff.values():
        days=Counter(x.session_date for x in part)
        bad["Quá ca/ngày"]+=sum(v>cfg["cap"] and (not ignore_fixed or any(key(x) not in locked and x.session_date==d for x in part)) for d,v in days.items())
        part=ordered(part)
        for x,y in combinations(part,2):
            if (y.session_date-x.session_date).days>3 or (ignore_fixed and key(x) in locked and key(y) in locked):continue
            if missing_time(plan,cfg,x,y):bad["Trùng giờ hoặc thiếu giờ đi đường"]+=1
    return +bad

def trips(rows,plan,cfg):
    staff=defaultdict(list)
    for r in ordered(rows):staff[r.lecturer].append(r)
    out=[]
    for teacher,part in sorted(staff.items()):
        current=None
        for x in part:
            site=city(plan,x)
            if site==cfg["home"]:
                current=None
                continue
            d=x.session_date
            if not current or current["site"]!=site or (d-current["last"]).days>cfg["wait"]+1 or (d-current["first"]).days>=cfg["span"]:
                current=dict(site=site,teacher=teacher,first=d,days=set(),codes=set(),hours=0)
                out.append(current)
            current.update(last=d,hours=current["hours"]+x.hours)
            current["codes"].add(x.schedule_id)
            current["days"].add(d)
    for t in out:
        t["duration"]=(t["last"]-t["first"]).days+1
        t["idle"]=t["duration"]-len(t["days"])
    return out

def metrics(rows,plan,cfg):
    tt=trips(rows,plan,cfg)
    days=sum(t["duration"] for t in tt)
    return {"Chuyến":len(tt),"Ngày người đi tỉnh":days,"Ngày chờ":sum(t["idle"] for t in tt),
        "Chuyến nhiều môn":sum(len(t["codes"])>1 for t in tt),
        "Ngày người giảng toàn kỳ":len({(x.lecturer,x.session_date) for x in rows}),
        "Vượt hạn":sum(late(plan,x) for x in rows),
        "Dự toán (đ)":len(tt)*cfg["fare"]+days*cfg["perday"]}

def seed(rows,plan,cfg,locked):
    """Repair travel and workload before optimizing. Keep locked rows in place."""
    taken=defaultdict(list)
    staff=defaultdict(list)
    result=[]
    def put(r):
        taken[r.session_date].append(r)
        staff[r.lecturer].append(r)
        result.append(r)
    for x in rows:
        if key(x) in locked:put(x)
    courses=defaultdict(list)
    for x in rows:courses[x.schedule_id].append(x)
    def priority(kv):
        info=plan["courses"][kv[0]]
        if cfg.get("order")=="short":return (date.fromisoformat(info["end"])-date.fromisoformat(info["start"])).days
        return info["start" if cfg.get("order")=="start" else "end"]
    for k,group in sorted(courses.items(),key=priority):
        floor=0
        start=date.fromisoformat(plan["courses"][k]["start"])
        for n in sorted({x.stt for x in group}):
            previous=floor
            loose=n in plan["courses"][k].get("flex",[])
            if loose:floor=0
            stage=[]
            for x in sorted([r for r in group if r.stt==n],key=stamp):
                if key(x) in locked:
                    stage.append(x)
                    continue
                first=max(start,date.fromordinal(floor//1440) if floor else start)
                found=None
                for j in range(370):
                    d=first+timedelta(days=j)
                    for s in slots(plan,x,d):
                        y=x._replace(session_date=d,shift=s)
                        if not allowed_load(plan,y,taken[d]):continue
                        if stamp(y)<floor or any(overlaps(s,z.shift) and room_or_class(y,z) for z in taken[d]):continue
                        for t in ([x.lecturer]+[p for p in pool(plan,x) if p!=x.lecturer] if cfg["sub"] else [x.lecturer]):
                            candidate=y._replace(lecturer=t)
                            if not free(plan,candidate) or sum(z.lecturer==t for z in taken[d])>=cfg["cap"]:continue
                            if any(missing_time(plan,cfg,candidate,z) for z in staff[t] if abs((z.session_date-d).days)<=3):continue
                            found=candidate
                            break
                        if found:break
                    if found:break
                if not found:return None
                put(found)
                stage.append(found)
            floor=previous if loose else max(map(end,stage))
    return ordered(result)

def assign(rows,plan,cfg,locked,mode):
    from ortools.sat.python import cp_model
    m=cp_model.CpModel()
    choices=[]
    daily=defaultdict(list)
    cost=[]
    trip,person,rank=[(12,4,8),(110,30,1),(50,15,3)][mode]
    for x in rows:
        vs=[]
        names=pool(plan,x) if cfg["sub"] and key(x) not in locked else [x.lecturer]
        for t in names:
            y=x._replace(lecturer=t)
            if key(x) not in locked and not free(plan,y):continue
            v=m.new_bool_var("")
            vs.append((v,y))
            daily[t,x.session_date].append((v,y))
            cost.append(v*(rank*names.index(t)+(x.lecturer!=t)))
            m.add_hint(v,int(t==x.lecturer))
        m.add_exactly_one([v for v,_ in vs])
        choices.append(vs)
    sites={}
    for (t,d),part in daily.items():
        m.add(sum(v for v,_ in part)<=max(cfg["cap"],sum(key(x) in locked for _,x in part)))
        for dt in range(4):
            previous=daily.get((t,d-timedelta(days=dt)),[])
            pairs=combinations(part,2) if not dt else ((a,b) for a in part for b in previous)
            for (v,x),(u,y) in pairs:
                if (key(x) not in locked or key(y) not in locked) and missing_time(plan,cfg,x,y):m.add(v+u<=1)
        locations=defaultdict(list)
        for v,x in part:locations[city(plan,x)].append(v)
        for site,vs in locations.items():
            active=m.new_bool_var("")
            m.add_max_equality(active,vs)
            sites[t,site,d]=active
            cost.append(person*active)
    for (t,site,d),v in sites.items():
        if site==cfg["home"]:continue
        begin=m.new_bool_var("")
        m.add(begin>=v-sum(sites.get((t,site,d-timedelta(days=i)),0) for i in range(1,cfg["wait"]+2)))
        cost.append(trip*begin)
    m.minimize(sum(cost))
    solver=cp_model.CpSolver()
    solver.parameters.max_time_in_seconds=5
    solver.parameters.max_deterministic_time=0.6
    solver.parameters.num_search_workers=1
    status=solver.solve(m)
    if status not in (cp_model.OPTIMAL,cp_model.FEASIBLE):return rows,"Giữ lịch khả thi"
    return [next(y for v,y in vs if solver.value(v)) for vs in choices],"CP-SAT"

def improve(rows,plan,cfg,locked,mode):
    """Move lessons across permitted slots and course boundaries, checking both neighbours."""
    staff=defaultdict(list)
    byday=defaultdict(list)
    courses=defaultdict(list)
    def index(x,add):
        for a in (staff[x.lecturer],byday[x.session_date],courses[x.schedule_id]):
            a.append(x) if add else a.remove(x)
    for x in rows:index(x,True)
    wtrip,wday,wlate=[(6,2,1000),(100,32,1000),(45,15,1000)][mode]
    def score(x,part):
        tt=trips(part,plan,cfg)
        return (wtrip*len(tt)+wday*sum(t["duration"] for t in tt)+
            4*len({z.session_date for z in part})+wlate*late(plan,x))
    for x in ordered(rows):
        if key(x) in locked:continue
        part=staff[x.lecturer]
        best=x
        bestscore=score(x,part)
        index(x,False)
        group=courses[x.schedule_id]
        lo=max([end(z) for z in group if z.stt<x.stt and not flexible(plan,z) and not flexible(plan,x)] or [0])
        hi=min([stamp(z) for z in group if z.stt>x.stt and not flexible(plan,z) and not flexible(plan,x)] or [10**12])
        days={x.session_date+timedelta(days=i) for i in range(-3,4)}
        for z in part:
            if city(plan,x)==city(plan,z):
                days.update(z.session_date+timedelta(days=i) for i in (-1,0,1))
        for d in sorted(days):
            if not lo//1440<=d.toordinal()<=hi//1440:continue
            if sum(z.lecturer==x.lecturer for z in byday[d])>=cfg["cap"]:continue
            for s in slots(plan,x,d):
                y=x._replace(session_date=d,shift=s)
                if not allowed_load(plan,y,byday[d]):continue
                if stamp(y)<lo or end(y)>hi or not free(plan,y):continue
                if d>max(x.session_date,date.fromisoformat(plan["courses"][x.schedule_id]["end"])):continue
                if any(overlaps(s,z.shift) and room_or_class(y,z) for z in byday[d]):continue
                if any(missing_time(plan,cfg,y,z) for z in part if abs((z.session_date-d).days)<=3):continue
                val=score(y,part+[y])
                if val<bestscore:bestscore,best=val,y
        index(best,True)
    return ordered([x for group in courses.values() for x in group])

def solve(rows,plan,cfg,locked):
    base=None
    if not cfg.get("fresh") and not validate(rows,plan,cfg,rows,locked,True):base=rows
    if not base:
        candidates=[]
        for order in ("end","short","start"):
            candidate=seed(rows,plan,dict(cfg,order=order),locked)
            if candidate and not validate(candidate,plan,cfg,rows,locked,True):
                candidates.append(candidate)
        if candidates:base=min(candidates,key=lambda v:(sum(late(plan,x) for x in v),sum(stamp(x) for x in v)))
    if not base or validate(base,plan,cfg,rows,locked,True):return {}
    solutions={"Mốc so sánh":base}
    for i,name in enumerate(MODES):
        assigned,method=assign(base,plan,cfg,locked,i)
        refined=improve(assigned,plan,cfg,locked,i)
        if not validate(refined,plan,cfg,rows,locked,True):
            solutions[name+" · "+method]=refined
    return solutions
