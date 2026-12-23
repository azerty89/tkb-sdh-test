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

def continuity(rows,plan):
    """Count re-entries per course, treating concurrent groups as one teaching slot."""
    courses=defaultdict(dict)
    days=defaultdict(set)
    for x in ordered(rows):
        courses[x.schedule_id].setdefault(stamp(x),set()).add(x.lecturer)
        days[x.lecturer,city(plan,x)].add(x.session_date)
    returns=0
    for slots_by_time in courses.values():
        seen=set()
        previous=set()
        for people in slots_by_time.values():
            returns+=len((people-previous)&seen)
            seen.update(people)
            previous=people
    breaks=sum(d-timedelta(days=1) not in dates for dates in days.values() for d in dates)-len(days)
    return {"Lượt quay lại":returns,"Đợt dạy tách thêm":breaks}


def compact_days(rows,plan,cfg,locked):
    """Pack into neighbouring dates, without adding re-entries or late sessions."""
    days=defaultdict(list)
    courses=defaultdict(list)
    staff=defaultdict(list)
    def index(x,add):
        for bucket in (days[x.session_date],courses[x.schedule_id],staff[x.lecturer]):
            bucket.append(x) if add else bucket.remove(x)
    for x in rows:index(x,True)
    for x in ordered(rows):
        if key(x) in locked:continue
        group=courses[x.schedule_id]
        site=city(plan,x)
        other=staff[x.lecturer]
        nearby={z.session_date for z in other if z!=x and city(plan,z)==site}
        if not nearby:continue
        def score(y):
            dates=nearby|{y.session_date}
            return (late(plan,y),continuity(group+[y],plan)["Lượt quay lại"],
                    sum(d-timedelta(days=1) not in dates for d in dates),len(dates))
        index(x,False)
        best=x
        value=score(x)
        fixed=[z for z in group if not flexible(plan,z) and not flexible(plan,x)]
        lo=max((end(z) for z in fixed if z.stt<x.stt),default=0)
        hi=min((stamp(z) for z in fixed if z.stt>x.stt),default=10**12)
        targets={d+timedelta(days=n) for d in nearby for n in (0,1,-1)}
        for d in sorted(targets,key=lambda d:(abs((d-x.session_date).days),d)):
            if not lo//1440<=d.toordinal()<=hi//1440:continue
            if d>max(x.session_date,date.fromisoformat(plan["courses"][x.schedule_id]["end"])):continue
            if sum(z.lecturer==x.lecturer for z in days[d])>=cfg["cap"]:continue
            for s in slots(plan,x,d):
                y=x._replace(session_date=d,shift=s)
                if stamp(y)<lo or end(y)>hi or not free(plan,y) or not allowed_load(plan,y,days[d]):continue
                if any(overlaps(s,z.shift) and room_or_class(y,z) for z in days[d]):continue
                if any(missing_time(plan,cfg,y,z) for z in other if abs((z.session_date-d).days)<=3):continue
                trial=score(y)
                if trial<value:best,value=y,trial
        index(best,True)
    return ordered([x for group in courses.values() for x in group])


def block_order(rows,plan,cfg,locked):
    """Permute whole simultaneous sessions, keeping each teacher, room and group."""
    from ortools.sat.python import cp_model
    by_course=defaultdict(list)
    for x in ordered(rows):
        by_course[x.schedule_id].append(x)
    for code,part in by_course.items():
        if not any(flexible(plan,x) and key(x) not in locked for x in part):
            continue
        bundles=defaultdict(list)
        for x in part:
            bundles[stamp(x)].append(x)
        blocks=list(bundles.values())
        if not 2<=len(blocks)<=64:
            continue
        outside=defaultdict(list)
        for k,group in by_course.items():
            if k!=code:
                for x in group:
                    outside[x.session_date].append(x)
        model=cp_model.CpModel()
        targets=defaultdict(list)
        teach=defaultdict(list)
        daily=defaultdict(list)
        moves=[]
        for i,block in enumerate(blocks):
            fixed=any(key(x) in locked or not flexible(plan,x) for x in block)
            opts=[]
            for j,dest in enumerate(blocks):
                if i!=j and (fixed or len(block)!=len(dest)):
                    continue
                day=dest[0].session_date
                trial=[x._replace(session_date=day,shift=dest[0].shift) for x in block]
                if i!=j:
                    if any(not free(plan,y) or y.shift not in slots(plan,y,day) for y in trial):
                        continue
                    if any(overlaps(y.shift,z.shift) and room_or_class(y,z)
                           for y in trial for z in outside[day]):
                        continue
                    if any(y.lecturer==z.lecturer and missing_time(plan,cfg,y,z)
                           for delta in range(-3,4) for z in outside.get(day+timedelta(days=delta),())
                           for y in trial):
                        continue
                v=model.new_bool_var("")
                model.add_hint(v,int(i==j))
                opts.append(v)
                targets[j].append((v,trial))
                if i!=j:moves.append(v)
                for y in trial:
                    teach[y.lecturer,j].append(v)
                    daily[y.lecturer,day].append(v)
            model.add_exactly_one(opts)
        for options in targets.values():
            model.add_exactly_one([v for v,_ in options])
        active={}
        for (person,day),vs in daily.items():
            used=sum(z.lecturer==person for z in outside[day])
            model.add(sum(vs)<=cfg["cap"]-used)
            active[person,day]=model.new_bool_var("")
            model.add_max_equality(active[person,day],vs)
        starts=[]
        for (person,j),vs in teach.items():
            begin=model.new_bool_var("")
            model.add(begin>=sum(vs)-sum(teach.get((person,j-1),())))
            starts.append(begin)
        breaks=[]
        site=city(plan,part[0])
        days={x.session_date for x in part}
        def present(person,d):
            if any(z.lecturer==person and city(plan,z)==site for z in outside.get(d,())):
                return 1
            return active.get((person,d),0)
        one=timedelta(days=1)
        for person in sorted({x.lecturer for x in part}):
            for day in sorted(days|{d+one for d in days}):
                begin=model.new_bool_var("")
                model.add(begin>=present(person,day)-present(person,day-one))
                breaks.append(begin)
        n=len(blocks)+1
        model.minimize((sum(starts)*(len(breaks)+1)+sum(breaks))*n+sum(moves))
        solver=cp_model.CpSolver()
        solver.parameters.num_search_workers=1
        solver.parameters.max_deterministic_time=0.08
        solver.parameters.max_time_in_seconds=0.5
        if solver.solve(model) not in (cp_model.FEASIBLE,cp_model.OPTIMAL):
            continue
        candidate=[x for j in range(len(blocks)) for v,trial in targets[j] if solver.value(v) for x in trial]
        old=[x for group in by_course.values() for x in group]
        new=[x for x in old if x.schedule_id!=code]+candidate
        if (tuple(continuity(new,plan).values())<tuple(continuity(old,plan).values())
                and not validate(new,plan,cfg,rows,locked,True)):
            by_course[code]=candidate
    return ordered([x for group in by_course.values() for x in group])


def metrics(rows,plan,cfg):
    tt=trips(rows,plan,cfg)
    days=sum(t["duration"] for t in tt)
    return {**continuity(rows,plan),"Chuyến":len(tt),"Ngày người đi tỉnh":days,"Ngày chờ":sum(t["idle"] for t in tt),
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
        sequence=sorted({x.stt for x in group})
        pack=cfg.get("pack") and all(flexible(plan,x) and key(x) not in locked for x in group)
        if pack:
            teachers={n:{x.lecturer for x in group if x.stt==n} for n in sequence}
            remaining=set(sequence)
            sequence=[]
            last=set()
            seen=set()
            while remaining:
                n=min(remaining,key=lambda n:(len((teachers[n]-last)&seen),-len(teachers[n]&last),n))
                remaining.remove(n)
                sequence.append(n)
                last=teachers[n]
                seen.update(last)
        for n in sequence:
            previous=floor
            loose=not pack and n in plan["courses"][k].get("flex",[])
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

class OrderConflict(ValueError):
    """A requested teaching sequence cannot be used for this preview."""


def teaching_blocks(rows,plan,cfg):
    """Apply the selected sequence independently per course or destination."""
    selected=set(cfg["order_codes"])
    groups=defaultdict(lambda:defaultdict(list))
    for x in rows:
        if x.schedule_id in selected:
            scope=city(plan,x) if cfg.get("by_place") else x.schedule_id
            groups[scope][x.lecturer].append(x)
    names=cfg["teacher_order"]
    actual={x.lecturer for x in rows if x.schedule_id in selected}
    if not groups or set(names)!=actual or len(set(names))!=len(names):
        raise OrderConflict("Danh sách giảng viên đã thay đổi. Chọn lại thứ tự.")
    for scope,parts in sorted(groups.items()):
        yield scope,[(name,parts[name]) for name in names if name in parts]


def next_start(part,cfg):
    if cfg.get("next_day",True):
        return (max(x.session_date for x in part).toordinal()+1)*1440
    return max(map(end,part))


def ordered_teaching(rows,plan,cfg,locked):
    """Construct teacher blocks. Never fall back to an unordered solution."""
    fixed=[x for x in rows if key(x) in locked]
    if any(x.schedule_id not in cfg["order_codes"] and key(x) not in locked for x in rows):
        raise OrderConflict("Cần khóa các buổi ngoài phạm vi đã chọn.")
    taken=defaultdict(list)
    for x in fixed:taken[x.session_date].append(x)
    out=fixed[:]
    for scope,blocks in teaching_blocks(rows,plan,cfg):
        floor=0
        for index,(name,part) in enumerate(blocks):
            pinned=[x for x in part if key(x) in locked]
            following=[x for _,later in blocks[index+1:] for x in later if key(x) in locked]
            limit=min((stamp(x) for x in following),default=10**12)
            if any(stamp(x)<floor or next_start([x],cfg)>limit for x in pinned):
                raise OrderConflict(f"{scope} · Buổi khóa của {name} trái với thứ tự đã chọn.")
            pending=[x for x in part if key(x) not in locked]
            def priority(x):
                c=plan["courses"][x.schedule_id]
                return (not c.get("strict"),c["end"],x.schedule_id,x.stt,x.group_label)
            pending.sort(key=priority)
            placed=pinned[:]
            if pending:
                first=max(floor//1440,min(date.fromisoformat(plan["courses"][x.schedule_id]["start"]).toordinal() for x in pending))
                last=max(date.fromisoformat(plan["courses"][x.schedule_id]["end"]).toordinal() for x in pending)
                stop=min(limit//1440,max(first,last)+370)
                for ordinal in range(first,stop+1):
                    day=date.fromordinal(ordinal)
                    shifts=sorted({s for x in pending for s in slots(plan,x,day)},key=lambda s:SHIFTS[s])
                    for shift in shifts:
                        if sum(z.lecturer==name for z in taken[day])>=cfg["cap"]:break
                        for x in pending:
                            if shift not in slots(plan,x,day):continue
                            y=x._replace(session_date=day,shift=shift)
                            if stamp(y)<floor or next_start([y],cfg)>limit or not free(plan,y):continue
                            if not flexible(plan,x) and any(z.schedule_id==x.schedule_id and not flexible(plan,z)
                                    and ((z.stt<x.stt and end(z)>stamp(y)) or (z.stt>x.stt and stamp(z)<end(y)))
                                    for z in placed):continue
                            if not allowed_load(plan,y,taken[day]):continue
                            if any(overlaps(shift,z.shift) and room_or_class(y,z) for z in taken[day]):continue
                            if any(z.lecturer==name and missing_time(plan,cfg,y,z)
                                   for delta in range(-3,4) for z in taken.get(day+timedelta(days=delta),())):continue
                            pending.remove(x)
                            taken[day].append(y)
                            placed.append(y)
                            out.append(y)
                            break
                    if not pending:break
                if pending:
                    x=pending[0]
                    raise OrderConflict(f"{scope} · Chưa tìm được ca cho {name}, bài {x.stt}, tổ {x.group_label} ({x.schedule_id}). Kiểm tra buổi khóa, lịch bận, ca và hạn kết thúc.")
            floor=next_start(placed,cfg)
    result=ordered(out)
    for scope,blocks in teaching_blocks(result,plan,cfg):
        for (_,a),(name,b) in zip(blocks,blocks[1:]):
            if next_start(a,cfg)>min(map(stamp,b)):
                raise OrderConflict(f"{scope} · Không thể giữ đúng lượt của {name}.")
    errors=validate(result,plan,cfg,rows,locked,True)
    if errors:
        raise OrderConflict("Chưa thể xếp theo thứ tự đã chọn. "+", ".join(errors)+". Kiểm tra quy tắc đảo bài và các buổi khóa.")
    return {"Theo thứ tự giảng viên":result}


def solve(rows,plan,cfg,locked):
    if cfg.get("teacher_order"):
        return ordered_teaching(rows,plan,cfg,locked)
    base=None
    if not cfg.get("fresh") and not validate(rows,plan,cfg,rows,locked,True):base=rows
    if not base:
        candidates=[]
        for order in ("end","short","start"):
            candidate=seed(rows,plan,dict(cfg,order=order),locked)
            if candidate and not validate(candidate,plan,cfg,rows,locked,True):
                candidates.append(candidate)
        if candidates:base=min(candidates,key=lambda v:(sum(late(plan,x) for x in v),sum(stamp(x) for x in v)))
    if not base and cfg.get("continuous") and any(flexible(plan,x) for x in rows):
        base=seed(rows,plan,dict(cfg,pack=True),locked)
    if not base or validate(base,plan,cfg,rows,locked,True):return {}
    solutions={"Mốc so sánh":base}
    for i,name in enumerate(MODES):
        assigned,method=assign(base,plan,cfg,locked,i)
        refined=improve(assigned,plan,cfg,locked,i)
        if not validate(refined,plan,cfg,rows,locked,True):
            solutions[name+" · "+method]=refined
    if cfg.get("continuous"):
        def priority(v):
            return (sum(late(plan,x) for x in v),*continuity(v,plan).values(),len(trips(v,plan,cfg)))
        start=min(solutions.values(),key=priority)
        if any(flexible(plan,x) for x in rows):
            packed=seed(rows,plan,dict(cfg,pack=True),locked)
            if packed and not validate(packed,plan,cfg,rows,locked,True) and priority(packed)<priority(start):
                start=packed
        grouped=block_order(start,plan,cfg,locked)
        compact=compact_days(grouped,plan,cfg,locked)
        if priority(compact)<priority(grouped) and not validate(compact,plan,cfg,rows,locked,True):
            grouped=compact
        if not validate(grouped,plan,cfg,rows,locked,True):
            solutions["Dạy liên tục · CP-SAT"]=grouped
    return solutions
