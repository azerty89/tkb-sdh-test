"""Offline, JSON-only teaching office mail simulation. All dates use the supplied local clock."""
from datetime import date, datetime, timedelta
from collections import Counter


def init():
    tasks = {}
    for i in range(1, 33):
        tasks[f"TEST-{i:02}"] = {
            "title": f"Nộp hồ sơ học phần thử nghiệm {i:02}",
            "recipient": f"gv{i:02}@example.invalid",
            "due": (date(2027, 3, 18) + timedelta(days=((i - 1 + 3) % 9) - 3)).isoformat(),
            "status": "pending", "last_sent": None, "reminders": 0,
        }
    return {"tasks": tasks, "events": []}


def _log(state, key, kind, now, message):
    state["events"].append({"task_id": key, "kind": kind, "at": now.isoformat(),
                            "message": message})


def _valid(key, task):
    try:
        date.fromisoformat(task["due"])
        return task["recipient"] == f"gv{int(key[5:]):02}@example.invalid"
    except (KeyError, ValueError, TypeError):
        return False


def approve(state, task_id, now: datetime):
    task = state["tasks"][task_id]
    if task["status"] != "pending":
        return
    if not _valid(task_id, task):
        _log(state, task_id, "error", now, "Chặn gửi do địa chỉ hoặc hạn không hợp lệ.")
        return
    task.update(status="sent", last_sent=now.isoformat())
    _log(state, task_id, "sent", now, "Đã duyệt và mô phỏng gửi thư lần đầu.")


def reply(state, task_id, kind, now: datetime):
    actions = {
        "complete": ("received", "Đã nhận đủ hồ sơ. Dừng nhắc."),
        "incomplete": ("revision", "Hồ sơ cần bổ sung."),
        "auto": (None, "Phản hồi tự động. Tiếp tục theo dõi."),
        "bounce": ("bounced", "Thư bị trả lại. Dừng nhắc và kiểm tra địa chỉ."),
    }
    if kind not in actions:
        raise ValueError("Loại phản hồi không hợp lệ")
    task = state["tasks"][task_id]
    if task["status"] not in ("sent", "revision"):
        return
    target, note = actions[kind]
    if target:
        task["status"] = target
    _log(state, task_id, kind, now, note)


def tick(state, now: datetime):
    """Run one local day, never replay missed sends or issue a real message."""
    today = now.date()
    daily = {e["kind"] for e in state["events"]
             if e["task_id"] == "ALL" and e["at"][:10] == today.isoformat()}
    deliveries = Counter((e["task_id"], e["at"][:10]) for e in state["events"]
                         if e["kind"] in ("sent", "reminder", "overdue"))
    errors = []
    for key, task in state["tasks"].items():
        if not _valid(key, task) or task["status"] == "bounced":
            errors.append(key)
            continue
        if task["status"] not in ("sent", "revision"):
            continue
        if task["reminders"] >= 3 or deliveries[key, today.isoformat()]:
            continue
        if not task["last_sent"] or task["last_sent"][:10] >= today.isoformat():
            continue
        remaining = (date.fromisoformat(task["due"]) - today).days
        if remaining not in (3, 1, 0) and remaining > 0:
            continue
        # Keep a slot for escalation after the deadline.
        if remaining >= 0 and task["reminders"] >= 2:
            continue
        kind = "overdue" if remaining < 0 else "reminder"
        note = (f"Quá hạn {-remaining} ngày." if remaining < 0 else
                f"Còn {remaining} ngày." if remaining else "Đến hạn hôm nay.")
        task["reminders"] += 1
        task["last_sent"] = now.isoformat()
        _log(state, key, kind, now, f"Nhắc lần {task['reminders']}. {note}")
    if "audit" not in daily:
        duplicates = sum(n - 1 for n in deliveries.values())
        _log(state, "ALL", "audit", now,
             f"Thư trùng theo ngày: {duplicates}. Lỗi cần kiểm tra: {', '.join(errors) or 'không có'}.")
    if "daily" not in daily:
        counts = Counter(t["status"] for t in state["tasks"].values())
        _log(state, "ALL", "daily", now,
             f"Chờ duyệt {counts['pending']} · Đã gửi {counts['sent']} · "
             f"Cần bổ sung {counts['revision']} · Đã nhận {counts['received']} · "
             f"Thư trả lại {counts['bounced']}.")
