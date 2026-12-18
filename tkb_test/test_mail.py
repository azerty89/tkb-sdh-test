import json
import unittest
from datetime import datetime, timedelta
from tkb_test.mail_sim import init, approve, reply, tick


class MailTests(unittest.TestCase):
    def setUp(self):
        self.s = init()
        self.now = datetime(2027, 3, 14, 8)
        self.key = "TEST-01"
        self.task = self.s["tasks"][self.key]

    def test_pending_and_daily(self):
        self.assertEqual(len(self.s["tasks"]), 32)
        tick(self.s, self.now)
        tick(self.s, self.now)
        self.assertEqual([e["kind"] for e in self.s["events"]], ["audit", "daily"])
        self.assertEqual(self.s, json.loads(json.dumps(self.s)))

    def test_approval_and_limit(self):
        for _ in range(2):
            approve(self.s, self.key, self.now)
        for days in range(10):
            for _ in range(2):
                tick(self.s, self.now + timedelta(days=days))
        rows = [e for e in self.s["events"] if e["task_id"] == self.key]
        self.assertEqual([e["kind"] for e in rows], ["sent", "reminder", "reminder", "overdue"])
        self.assertEqual(len({e["at"][:10] for e in rows}), 4)

    def test_auto_and_revision(self):
        approve(self.s, self.key, self.now)
        for kind, status in [("auto", "sent"), ("incomplete", "revision"), ("complete", "received")]:
            reply(self.s, self.key, kind, self.now)
            self.assertEqual(self.task["status"], status)
        tick(self.s, self.now + timedelta(days=8))
        self.assertEqual(self.task["reminders"], 0)

    def test_bounce(self):
        approve(self.s, self.key, self.now)
        reply(self.s, self.key, "bounce", self.now)
        tick(self.s, self.now + timedelta(days=8))
        self.assertEqual(self.task["reminders"], 0)
        self.assertIn(self.key, self.s["events"][-2]["message"])

    def test_invalid_and_duplicate(self):
        self.task["due"] = "bad"
        approve(self.s, self.key, self.now)
        self.assertEqual(self.task["status"], "pending")
        approve(self.s, "TEST-02", self.now)
        self.s["events"].append(self.s["events"][-1].copy())
        tick(self.s, self.now)
        self.assertIn("ngày: 1", self.s["events"][-2]["message"])
