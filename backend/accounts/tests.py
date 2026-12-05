from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

User = get_user_model()
PW = "Str0ng-pass-123"


def make_user(email, role="student", password=PW, **extra):
    return User.objects.create_user(username=email, email=email, password=password, role=role, **extra)


def auth_client(user):
    client = APIClient()
    resp = client.post("/api/auth/login/", {"email": user.email, "password": PW}, format="json")
    assert resp.status_code == 200, resp.content
    client.credentials(HTTP_AUTHORIZATION="Bearer " + resp.data["access"])
    client.tokens = resp.data
    return client


class HealthTests(TestCase):
    def test_health_is_public(self):
        resp = APIClient().get("/api/health/")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data["status"], "ok")


class AuthFlowTests(TestCase):
    def test_register_creates_student_even_if_role_is_requested(self):
        resp = APIClient().post("/api/auth/register/", {
            "email": "New@Example.com", "password": PW, "first_name": "Nia", "role": "admin",
            "is_staff": True, "is_superuser": True}, format="json")
        self.assertEqual(resp.status_code, 201, resp.content)
        user = User.objects.get(email="new@example.com")
        self.assertEqual(user.role, "student")
        self.assertFalse(user.is_staff or user.is_superuser)
        self.assertIn("access", resp.data)
        self.assertEqual(resp.data["user"]["role"], "student")

    def test_register_rejects_duplicate_email_case_insensitively(self):
        make_user("dup@example.com")
        resp = APIClient().post("/api/auth/register/", {"email": "DUP@example.com", "password": PW}, format="json")
        self.assertEqual(resp.status_code, 400)
        self.assertIn("email", resp.data["errors"])

    def test_register_rejects_weak_password_and_bad_timezone(self):
        resp = APIClient().post("/api/auth/register/", {"email": "a@example.com", "password": "123",
                                                         "timezone": "Mars/Base"}, format="json")
        self.assertEqual(resp.status_code, 400)
        self.assertIn("password", resp.data["errors"])
        self.assertIn("timezone", resp.data["errors"])

    def test_login_success_and_failure(self):
        make_user("s@example.com")
        ok = APIClient().post("/api/auth/login/", {"email": "S@example.com", "password": PW}, format="json")
        self.assertEqual(ok.status_code, 200)
        self.assertEqual(ok.data["user"]["email"], "s@example.com")
        bad = APIClient().post("/api/auth/login/", {"email": "s@example.com", "password": "nope"}, format="json")
        self.assertEqual(bad.status_code, 401)

    def test_refresh_rotates_and_old_token_is_blacklisted(self):
        make_user("s@example.com")
        client = APIClient()
        tokens = client.post("/api/auth/login/", {"email": "s@example.com", "password": PW}, format="json").data
        refreshed = client.post("/api/auth/refresh/", {"refresh": tokens["refresh"]}, format="json")
        self.assertEqual(refreshed.status_code, 200)
        self.assertIn("access", refreshed.data)
        replay = client.post("/api/auth/refresh/", {"refresh": tokens["refresh"]}, format="json")
        self.assertEqual(replay.status_code, 401)

    def test_logout_revokes_refresh_token(self):
        user = make_user("s@example.com")
        client = auth_client(user)
        refresh = client.tokens["refresh"]
        self.assertEqual(client.post("/api/auth/logout/", {"refresh": refresh}, format="json").status_code, 204)
        self.assertEqual(client.post("/api/auth/refresh/", {"refresh": refresh}, format="json").status_code, 401)
        # logging out twice is harmless
        self.assertEqual(client.post("/api/auth/logout/", {"refresh": refresh}, format="json").status_code, 204)

    def test_logout_rejects_garbage_and_foreign_tokens(self):
        a, b = make_user("a@example.com"), make_user("b@example.com")
        ca, cb = auth_client(a), auth_client(b)
        self.assertEqual(ca.post("/api/auth/logout/", {"refresh": "garbage"}, format="json").status_code, 400)
        self.assertEqual(ca.post("/api/auth/logout/", {"refresh": cb.tokens["refresh"]}, format="json").status_code, 403)

    def test_profile_requires_auth_and_ignores_role_changes(self):
        self.assertEqual(APIClient().get("/api/auth/profile/").status_code, 401)
        client = auth_client(make_user("s@example.com"))
        resp = client.patch("/api/auth/profile/", {"role": "admin", "first_name": "Sam",
                                                    "timezone": "Asia/Kolkata"}, format="json")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data["role"], "student")
        self.assertEqual(resp.data["first_name"], "Sam")
        self.assertEqual(client.patch("/api/auth/profile/", {"timezone": "Nope/Zone"}, format="json").status_code, 400)


class RoleTests(TestCase):
    def setUp(self):
        self.student = make_user("s@example.com")
        self.admin = make_user("admin@example.com", role="admin")

    def test_admin_flag_syncs_staff(self):
        self.assertTrue(self.admin.is_staff)
        self.assertFalse(self.student.is_staff)

    def test_student_cannot_use_admin_endpoints(self):
        client = auth_client(self.student)
        self.assertEqual(client.get("/api/admin/users/").status_code, 403)
        self.assertEqual(client.patch(f"/api/admin/users/{self.student.id}/", {"role": "admin"}, format="json").status_code, 403)
        self.student.refresh_from_db()
        self.assertEqual(self.student.role, "student")

    def test_anonymous_gets_401(self):
        self.assertEqual(APIClient().get("/api/admin/users/").status_code, 401)

    def test_admin_can_change_role_and_list_users(self):
        client = auth_client(self.admin)
        listing = client.get("/api/admin/users/")
        self.assertEqual(listing.status_code, 200)
        self.assertEqual(listing.data["count"], 2)
        resp = client.patch(f"/api/admin/users/{self.student.id}/", {"role": "admin"}, format="json")
        self.assertEqual(resp.status_code, 200)
        self.student.refresh_from_db()
        self.assertEqual(self.student.role, "admin")
        self.assertTrue(self.student.is_staff)

    def test_admin_cannot_demote_self(self):
        client = auth_client(self.admin)
        resp = client.patch(f"/api/admin/users/{self.admin.id}/", {"role": "student"}, format="json")
        self.assertEqual(resp.status_code, 400)

    def test_deactivated_user_cannot_login(self):
        client = auth_client(self.admin)
        client.patch(f"/api/admin/users/{self.student.id}/", {"is_active": False}, format="json")
        resp = APIClient().post("/api/auth/login/", {"email": "s@example.com", "password": PW}, format="json")
        self.assertEqual(resp.status_code, 401)
