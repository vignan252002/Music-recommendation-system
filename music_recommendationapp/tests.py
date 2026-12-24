from io import StringIO

from django.contrib.auth.hashers import check_password
from django.core import mail
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse

from .models import Admin, Customer, Keyword, Subscribers, Subscription

DETAILS = {
    "fullname": "Test User", "email": "test@example.com", "password": "first-pass-1",
    "mobile": "9876543210", "address": "1 Test Street", "city": "Hyderabad", "pincode": "500001",
}


@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
class PasswordTests(TestCase):
    def make_customer(self, **changes):
        return Customer.objects.create(**{**DETAILS, "status": "approved", **changes})

    def sign_in(self, email, key="email"):
        session = self.client.session
        session[key] = email
        session.save()

    def test_registration_stores_a_hash(self):
        self.client.post(reverse("customer_registration"), DETAILS)
        customer = Customer.objects.get()
        self.assertNotEqual(customer.password, DETAILS["password"])
        self.assertTrue(check_password(DETAILS["password"], customer.password))

    def test_old_plain_text_password_is_hashed_at_login(self):
        customer = self.make_customer()
        response = self.client.post(reverse("customer_login"), DETAILS)
        self.assertRedirects(response, reverse("verify_otp"))
        customer.refresh_from_db()
        self.assertTrue(check_password(DETAILS["password"], customer.password))
        response = self.client.post(reverse("verify_otp"), {"otp": self.client.session["otp"]})
        self.assertRedirects(response, reverse("customer_home"))

    def test_wrong_password_is_rejected(self):
        self.make_customer()
        self.client.post(reverse("customer_login"), {"email": DETAILS["email"], "password": "wrong"})
        self.assertNotIn("otp", self.client.session)
        self.assertEqual(len(mail.outbox), 0)

    def test_stored_hash_cannot_be_used_as_a_password(self):
        customer = self.make_customer()
        call_command("hash_passwords", stdout=StringIO())
        customer.refresh_from_db()
        self.client.post(reverse("customer_login"), {"email": DETAILS["email"], "password": customer.password})
        self.assertNotIn("otp", self.client.session)

    def test_customer_can_change_password(self):
        customer = self.make_customer()
        self.sign_in(customer.email)
        self.client.post(reverse("customer_change_password"),
                         {"old_password": DETAILS["password"], "new_password": "second-pass-2"})
        customer.refresh_from_db()
        self.assertTrue(check_password("second-pass-2", customer.password))

    def test_admin_login_and_change_password(self):
        admin = Admin.objects.create(email="admin@example.com", password="admin-pass-1")
        bad = self.client.post(reverse("admin_login"), {"email": admin.email, "password": "wrong"})
        self.assertTemplateUsed(bad, "admin_login.html")
        good = self.client.post(reverse("admin_login"), {"email": admin.email, "password": "admin-pass-1"})
        self.assertTemplateUsed(good, "admin_home.html")
        self.client.post(reverse("admin_change_password"),
                         {"old_password": "admin-pass-1", "new_password": "admin-pass-2"})
        admin.refresh_from_db()
        self.assertTrue(check_password("admin-pass-2", admin.password))

    def test_profile_update_keeps_and_hides_the_password(self):
        customer = self.make_customer(password="visible-secret")
        self.sign_in(customer.email)
        page = self.client.get(reverse("customer_edit", args=[customer.id]))
        self.assertNotContains(page, "visible-secret")
        self.client.post(reverse("customer_update"),
                         {**DETAILS, "id": customer.id, "city": "Warangal", "password": "hacked"})
        customer.refresh_from_db()
        self.assertEqual(customer.city, "Warangal")
        self.assertEqual(customer.password, "visible-secret")

    def test_reset_needs_the_otp(self):
        customer = self.make_customer()
        new = {"new_password": "third-pass-3", "confirm_password": "third-pass-3"}
        self.client.post(reverse("forgot_password"), {"email": customer.email})
        response = self.client.post(reverse("reset_password"), new)
        self.assertRedirects(response, reverse("forgot_password"))
        customer.refresh_from_db()
        self.assertEqual(customer.password, DETAILS["password"])

        self.client.post(reverse("verify_reset_otp"), {"otp": self.client.session["reset_otp"]})
        self.client.post(reverse("reset_password"), new)
        customer.refresh_from_db()
        self.assertTrue(check_password("third-pass-3", customer.password))

    def test_admin_pages_need_an_admin(self):
        customer = self.make_customer()
        pages = [reverse(name) for name in (
            "admin_home", "admin_change_password", "view_customer", "view_contact", "admin_view_subscribers",
            "add_album", "view_album", "update_album", "update_song", "add_free_album", "view_free_album",
            "free_update_album", "free_update_song", "add_category", "view_category", "add_plan", "view_plan")]
        pages += [reverse(name, args=[customer.id]) for name in (
            "admin_delete_customer", "edit_album", "delete_album", "add_song", "view_song", "edit_song",
            "delete_song", "admin_view_play_song", "free_edit_album", "free_delete_album", "add_free_song",
            "view_free_song", "free_edit_song", "free_delete_song", "admin_view_free_play_song",
            "delete_category", "plan_delete")]
        pages.append(reverse("admin_update_customer_status", args=[customer.id, "deactivated"]))
        for signed_in in (False, True):  # a visitor, then an ordinary customer
            if signed_in:
                self.sign_in(customer.email)
            for page in pages:
                with self.subTest(page=page, customer=signed_in):
                    self.assertRedirects(self.client.get(page), reverse("admin_login"))
        customer.refresh_from_db()
        self.assertEqual(customer.status, "approved")

    def test_admin_can_open_admin_pages_until_logout(self):
        Admin.objects.create(email="admin@example.com", password="admin-pass-1")
        self.client.post(reverse("admin_login"), {"email": "admin@example.com", "password": "admin-pass-1"})
        for name in ("admin_home", "view_customer", "view_contact", "admin_view_subscribers", "add_album",
                     "view_album", "view_free_album", "view_category", "add_plan", "view_plan"):
            with self.subTest(page=name):
                self.assertEqual(self.client.get(reverse(name)).status_code, 200)
        self.client.get(reverse("admin_logout"))
        self.assertRedirects(self.client.get(reverse("view_customer")), reverse("admin_login"))

    def test_customer_logout_ends_the_session(self):
        customer = self.make_customer()
        self.sign_in(customer.email)
        self.assertEqual(self.client.get(reverse("customer_profile")).status_code, 200)
        self.client.get(reverse("customer_logout"))
        self.assertRedirects(self.client.get(reverse("customer_profile")), reverse("customer_login"))

    def test_customer_cannot_change_someone_else(self):
        me, other = self.make_customer(), self.make_customer(email="other@example.com")
        keyword = Keyword.objects.create(email=other.email, keyword="folk")
        self.sign_in(me.email)
        self.assertRedirects(self.client.get(reverse("customer_edit", args=[other.id])), reverse("customer_profile"))
        self.client.post(reverse("customer_update"), {**DETAILS, "id": other.id, "city": "Pune", "email": "new@example.com"})
        self.client.get(reverse("delete_keyword", args=[keyword.id]))
        me.refresh_from_db()
        other.refresh_from_db()
        self.assertEqual((me.city, me.email, other.city), ("Pune", DETAILS["email"], "Hyderabad"))
        self.assertTrue(Keyword.objects.filter(id=keyword.id).exists())

    def test_buying_a_plan_needs_no_card(self):
        customer = self.make_customer()
        plan = Subscription.objects.create(email="admin@example.com", title="Monthly", months=1, cost=99, discount=0)
        self.sign_in(customer.email)
        page = self.client.get(reverse("buy_plan", args=[plan.id]))
        self.assertNotContains(page, "cvv")
        self.assertNotContains(page, "card_number")
        self.client.post(reverse("buy_plan", args=[plan.id]), {"holder_name": "Test User", "bank_name": "Test Bank"})
        self.assertEqual(Subscribers.objects.get().customer_email, customer.email)
        self.sign_in("admin@example.com", key="admin_email")
        self.assertContains(self.client.get(reverse("admin_view_subscribers")), "Test Bank")
