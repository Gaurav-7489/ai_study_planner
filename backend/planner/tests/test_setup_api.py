from datetime import timedelta

from django.test import TestCase
from django.utils import timezone

from planner.models import Availability, BlockedDate, Exam, Subject, SubjectTemplate, TemplateTopic, Topic

from .helpers import auth_client, make_subject, make_user


class SyllabusCrudTests(TestCase):
    def setUp(self):
        self.alice = make_user("alice@example.com")
        self.client_a = auth_client(self.alice)

    def test_subject_topic_exam_crud(self):
        r = self.client_a.post("/api/subjects/", {"name": "Physics", "color": "#ff0000"}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        sid = r.data["id"]
        t = self.client_a.post("/api/topics/", {"subject": sid, "name": "Optics", "difficulty": 4, "estimated_minutes": 90}, format="json")
        self.assertEqual(t.status_code, 201, t.content)
        exam_date = (timezone.now() + timedelta(days=20)).date().isoformat()
        e = self.client_a.post("/api/exams/", {"subject": sid, "date": exam_date}, format="json")
        self.assertEqual(e.status_code, 201, e.content)
        self.assertEqual(e.data["days_remaining"], 20)
        detail = self.client_a.get(f"/api/subjects/{sid}/").data
        self.assertEqual(detail["total_minutes"], 90)
        self.assertEqual(detail["exam"]["date"], exam_date)
        self.assertEqual(self.client_a.patch(f"/api/topics/{t.data['id']}/", {"difficulty": 5}, format="json").data["difficulty"], 5)
        self.assertEqual(self.client_a.delete(f"/api/subjects/{sid}/").status_code, 204)
        self.assertFalse(Topic.objects.exists() or Exam.objects.exists())

    def test_topic_validation(self):
        s = make_subject(self.alice)
        base = {"subject": s.id, "name": "X", "difficulty": 3, "estimated_minutes": 30}
        for bad, field in [({"difficulty": 0}, "difficulty"), ({"difficulty": 6}, "difficulty"),
                           ({"estimated_minutes": 2}, "estimated_minutes"), ({"name": "algebra"}, "name")]:
            r = self.client_a.post("/api/topics/", {**base, **bad}, format="json")
            self.assertEqual(r.status_code, 400, bad)
            self.assertIn(field, r.data["errors"], bad)

    def test_duplicate_subject_name_and_second_exam_rejected(self):
        make_subject(self.alice, "Maths")
        self.assertEqual(self.client_a.post("/api/subjects/", {"name": "maths"}, format="json").status_code, 400)
        s = make_subject(self.alice, "Chem", exam=(timezone.now() + timedelta(days=5)).date())
        r = self.client_a.post("/api/exams/", {"subject": s.id, "date": (timezone.now() + timedelta(days=9)).date().isoformat()}, format="json")
        self.assertEqual(r.status_code, 400)
        self.assertIn("subject", r.data["errors"])

    def test_exam_in_past_rejected_and_countdown_uses_student_timezone(self):
        s = make_subject(self.alice)
        yesterday = (timezone.now() - timedelta(days=2)).date().isoformat()
        self.assertEqual(self.client_a.post("/api/exams/", {"subject": s.id, "date": yesterday}, format="json").status_code, 400)
        # Pacific/Kiritimati is UTC+14: its local date is usually "tomorrow" relative to UTC.
        self.alice.timezone = "Pacific/Kiritimati"
        self.alice.save()
        from planner.timeutil import local_today
        target = local_today(self.alice) + timedelta(days=3)
        r = self.client_a.post("/api/exams/", {"subject": s.id, "date": target.isoformat()}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(r.data["days_remaining"], 3)

    def test_pagination_shape(self):
        for i in range(25):
            make_subject(self.alice, f"S{i:02d}", topics=())
        r = self.client_a.get("/api/subjects/")
        self.assertEqual((r.data["count"], len(r.data["results"])), (25, 20))
        self.assertEqual(len(self.client_a.get("/api/subjects/?page=2").data["results"]), 5)
        self.assertEqual(len(self.client_a.get("/api/subjects/?page_size=100").data["results"]), 25)

    def test_template_import(self):
        admin = make_user("adm@example.com", role="admin")
        tpl = SubjectTemplate.objects.create(name="Networks", created_by=admin)
        TemplateTopic.objects.create(template=tpl, name="OSI model", difficulty=2, estimated_minutes=45)
        r = self.client_a.post("/api/subjects/import-template/", {"template": tpl.id}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(len(r.data["topics"]), 1)
        self.assertEqual(self.client_a.post("/api/subjects/import-template/", {"template": tpl.id}, format="json").status_code, 400)


class AvailabilityTests(TestCase):
    def setUp(self):
        self.alice = make_user("alice@example.com")
        self.c = auth_client(self.alice)

    def test_bulk_upsert_and_validation(self):
        week = [{"weekday": d, "minutes": 120 if d < 5 else 0} for d in range(7)]
        r = self.c.put("/api/availability/bulk/", week, format="json")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(sum(x["minutes"] for x in r.data), 600)
        week[0]["minutes"] = 90
        self.c.put("/api/availability/bulk/", week, format="json")
        self.assertEqual(Availability.objects.filter(user=self.alice).count(), 7)
        self.assertEqual(Availability.objects.get(user=self.alice, weekday=0).minutes, 90)
        self.assertEqual(self.c.put("/api/availability/bulk/", [{"weekday": 7, "minutes": 10}], format="json").status_code, 400)
        self.assertEqual(self.c.put("/api/availability/bulk/", [{"weekday": 1, "minutes": 1441}], format="json").status_code, 400)
        self.assertEqual(self.c.put("/api/availability/bulk/", [{"weekday": 1, "minutes": 5}, {"weekday": 1, "minutes": 6}], format="json").status_code, 400)

    def test_blocked_dates_unique_and_filterable(self):
        self.assertEqual(self.c.post("/api/blocked-dates/", {"date": "2030-01-05", "reason": "Trip"}, format="json").status_code, 201)
        self.assertEqual(self.c.post("/api/blocked-dates/", {"date": "2030-01-05"}, format="json").status_code, 400)
        self.c.post("/api/blocked-dates/", {"date": "2030-02-01"}, format="json")
        r = self.c.get("/api/blocked-dates/?date_from=2030-01-20")
        self.assertEqual(r.data["count"], 1)


class CrossStudentIsolationTests(TestCase):
    """Two students: neither may read, change or reference the other's records."""

    def setUp(self):
        self.alice, self.bob = make_user("alice@example.com"), make_user("bob@example.com")
        self.ca, self.cb = auth_client(self.alice), auth_client(self.bob)
        future = (timezone.now() + timedelta(days=30)).date()
        self.a_subject = make_subject(self.alice, "Alice Maths", exam=future)
        self.a_topic = self.a_subject.topics.first()
        self.a_block = BlockedDate.objects.create(user=self.alice, date=future)
        self.b_subject = make_subject(self.bob, "Bob Art")

    def test_lists_are_scoped(self):
        self.assertEqual(self.cb.get("/api/subjects/").data["count"], 1)
        self.assertEqual(self.cb.get("/api/topics/").data["count"], 1)
        self.assertEqual(self.cb.get("/api/exams/").data["count"], 0)
        self.assertEqual(self.cb.get("/api/blocked-dates/").data["count"], 0)

    def test_detail_update_delete_are_404(self):
        for url in (f"/api/subjects/{self.a_subject.id}/", f"/api/topics/{self.a_topic.id}/",
                    f"/api/exams/{self.a_subject.exam.id}/", f"/api/blocked-dates/{self.a_block.id}/"):
            self.assertEqual(self.cb.get(url).status_code, 404, url)
            self.assertEqual(self.cb.patch(url, {"name": "hacked", "reason": "x"}, format="json").status_code, 404, url)
            self.assertEqual(self.cb.delete(url).status_code, 404, url)
        self.a_subject.refresh_from_db()
        self.assertEqual(self.a_subject.name, "Alice Maths")
        self.assertTrue(Topic.objects.filter(pk=self.a_topic.pk).exists())

    def test_related_ids_are_validated(self):
        r = self.cb.post("/api/topics/", {"subject": self.a_subject.id, "name": "Sneaky", "difficulty": 1, "estimated_minutes": 10}, format="json")
        self.assertEqual(r.status_code, 400)
        self.assertIn("subject", r.data["errors"])
        r = self.cb.post("/api/exams/", {"subject": self.a_subject.id, "date": "2099-01-01"}, format="json")
        self.assertEqual(r.status_code, 400)
        # moving own topic into someone else's subject is rejected too
        bt = self.b_subject
        t = Topic.objects.create(subject=bt, name="Own", difficulty=2, estimated_minutes=30)
        r = self.cb.patch(f"/api/topics/{t.id}/", {"subject": self.a_subject.id}, format="json")
        self.assertEqual(r.status_code, 400)
        t.refresh_from_db()
        self.assertEqual(t.subject_id, bt.id)

    def test_anonymous_blocked(self):
        from rest_framework.test import APIClient
        for url in ("/api/subjects/", "/api/topics/", "/api/exams/", "/api/availability/", "/api/blocked-dates/"):
            self.assertEqual(APIClient().get(url).status_code, 401, url)

    def test_student_cannot_touch_admin_templates(self):
        self.assertEqual(self.ca.get("/api/admin/templates/").status_code, 403)
        self.assertEqual(self.ca.post("/api/admin/templates/", {"name": "x"}, format="json").status_code, 403)


class AdminTemplateTests(TestCase):
    def setUp(self):
        self.admin = make_user("adm@example.com", role="admin")
        self.ca = auth_client(self.admin)

    def test_admin_template_crud_with_topics(self):
        body = {"name": "Web Tech", "description": "d", "color": "#112233", "is_active": True,
                "topics": [{"name": "HTML", "difficulty": 2, "estimated_minutes": 60, "position": 9},
                           {"name": "CSS", "difficulty": 3, "estimated_minutes": 90}]}
        r = self.ca.post("/api/admin/templates/", body, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual([t["name"] for t in r.data["topics"]], ["HTML", "CSS"])  # positions are server-assigned
        tid = r.data["id"]
        r = self.ca.put(f"/api/admin/templates/{tid}/", {**body, "topics": [{"name": "JS", "difficulty": 4, "estimated_minutes": 120}]}, format="json")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual([t["name"] for t in r.data["topics"]], ["JS"])
        dup = {**body, "name": "Dup", "topics": [{"name": "A", "difficulty": 1, "estimated_minutes": 10}, {"name": "a", "difficulty": 1, "estimated_minutes": 10}]}
        self.assertEqual(self.ca.post("/api/admin/templates/", dup, format="json").status_code, 400)
        self.assertEqual(self.ca.delete(f"/api/admin/templates/{tid}/").status_code, 204)
        self.assertFalse(SubjectTemplate.objects.exists())
