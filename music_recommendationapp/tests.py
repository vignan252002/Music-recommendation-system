import tempfile
from datetime import timedelta
from io import BytesIO, StringIO
from pathlib import Path
from unittest.mock import patch

from django.contrib.auth.hashers import check_password
from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import RequestFactory, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from .management.commands.update_new_songs import choose
from .media import serve_media
from .models import (
    Admin, Album, Category, Customer, CustomerListenHistory, FreeAlbum, FreeSong, Keyword, Song, Subscribers,
    Subscription, UserPlaylist,
)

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
        self.client.post(reverse("customer_registration"), {**DETAILS, "adult": "on"})
        customer = Customer.objects.get()
        self.assertNotEqual(customer.password, DETAILS["password"])
        self.assertTrue(check_password(DETAILS["password"], customer.password))

    def test_registration_needs_an_adult_and_skips_the_address(self):
        page = self.client.post(reverse("customer_registration"), DETAILS)
        self.assertContains(page, "18 or older to register")
        self.assertFalse(Customer.objects.exists())
        self.client.post(reverse("customer_registration"), {**DETAILS, "adult": "on"})
        customer = Customer.objects.get()
        self.assertIsNotNone(customer.adult_confirmed_at)
        self.assertEqual((customer.address, customer.pincode), ("", None))

    def test_pages_do_not_load_google_fonts(self):
        page = self.client.get(reverse("customer_registration"))
        self.assertContains(page, reverse("privacy"))
        self.assertEqual(self.client.get(reverse("privacy")).status_code, 200)
        folder = Path(__file__).parent
        for file in [*folder.glob("templates/*.html"), *folder.glob("static/*.css")]:
            self.assertNotIn("fonts.googleapis", file.read_text(encoding="utf-8"), file.name)
        style = (folder / "static/style.css").read_text(encoding="utf-8")
        self.assertLess(style.rindex("@import"), style.index("@font-face"), "Browsers skip an @import after other rules")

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
            "add_album", "view_album", "add_free_album", "view_free_album",
            "add_category", "view_category", "add_plan", "view_plan")]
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


def cover(name="cover.png"):
    data = BytesIO()
    Image.new("RGB", (20, 20), "purple").save(data, "PNG")
    return SimpleUploadedFile(name, data.getvalue(), "image/png")


def audio(name="song.mp3", size=2000):
    return SimpleUploadedFile(name, b"0" * size, "audio/mpeg")


class MusicTests(TestCase):
    """The admin adds music and customers play it."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.enterClassContext(override_settings(MEDIA_ROOT=folder.name))

    def sign_in(self, email="test@example.com", key="email"):
        session = self.client.session
        session[key] = email
        session.save()

    def add_music(self, free=True, songs=("First",)):
        """Add an album and its songs through the admin pages."""
        self.sign_in("admin@example.com", "admin_email")
        kind = "free_" if free else ""
        self.client.post(reverse(f"add_{kind}album"), {"title": "Morning", "year": 2024, "image": cover()})
        album = (FreeAlbum if free else Album).objects.latest("id")
        for title in songs:
            self.client.post(reverse(f"add_{kind}song", args=[album.id]),
                             {"title": title, "singer": "Asha", "category": "Folk", "file": audio(f"{title}.mp3")})
        return album

    def subscribe(self, email="test@example.com"):
        plan = Subscription.objects.create(email="a@example.com", title="Monthly", months=1, cost=99, discount=0)
        today = timezone.localdate()
        Subscribers.objects.create(customer_email=email, subscription=plan, startdate=today,
                                   enddate=today + timedelta(days=30), holder_name="T", bank_name="B")

    def test_admin_adds_music_with_no_category_yet(self):
        for free in (True, False):
            with self.subTest(free=free):
                album = self.add_music(free)
                song = (FreeSong if free else Song).objects.get()
                self.assertEqual((song.album_id, song.title, album.email), (album.id, "First", "admin@example.com"))
        self.assertEqual(Category.objects.get().category, "Folk")

    def test_admin_sees_why_a_song_was_not_saved(self):
        album = self.add_music(songs=())
        details = {"title": "Bad", "singer": "Asha", "category": "Folk"}
        for file in (audio("notes.txt"), audio("empty.mp3", 0), None):
            with self.subTest(file=file and file.name):
                page = self.client.post(reverse("add_free_song", args=[album.id]), {**details, **({"file": file} if file else {})})
                self.assertContains(page, "errorlist")
        self.assertFalse(FreeSong.objects.exists())

    def test_admin_edits_a_song_and_keeps_its_file(self):
        self.add_music()
        song = FreeSong.objects.get()
        self.client.post(reverse("free_edit_song", args=[song.id]), {"title": "New name", "singer": "Asha", "category": "folk"})
        changed = FreeSong.objects.get()
        self.assertEqual((changed.title, changed.file.name, changed.category), ("New name", song.file.name, "Folk"))

    def test_admin_edits_and_deletes(self):
        for free in (True, False):
            with self.subTest(free=free):
                album = self.add_music(free)
                song = album.freesong_set.get() if free else album.song_set.get()
                edit, view = ("free_edit_album", "view_free_song") if free else ("edit_album", "view_song")
                self.client.post(reverse(edit, args=[album.id]), {"title": "Evening", "year": 2025})
                album.refresh_from_db()
                self.assertEqual((album.title, album.year, bool(album.image)), ("Evening", 2025, True))
                self.assertContains(self.client.get(reverse(view, args=[album.id])), "First")
                self.client.get(reverse("free_delete_song" if free else "delete_song", args=[song.id]))
                self.assertNotContains(self.client.get(reverse(view, args=[album.id])), "First")

    def test_visitor_plays_a_free_song_from_the_home_page(self):
        album = self.add_music(songs=("First", "Second"))
        self.client.get(reverse("admin_logout"))
        self.assertContains(self.client.get(reverse("index")), reverse("customer_view_free_song", args=[album.id]))
        songs = list(FreeSong.objects.all())
        page = self.client.get(reverse("play_song", args=[songs[1].id]))
        for song in songs:
            self.assertContains(page, song.file.url)
        self.assertContains(self.client.get(reverse("customer_view_free_song", args=[album.id])), songs[0].file.url)
        self.assertFalse(CustomerListenHistory.objects.exists())

    def test_playing_is_saved_in_history(self):
        self.add_music(songs=("First", "Second"))
        self.sign_in()
        first, second = FreeSong.objects.all()
        self.client.get(reverse("play_song", args=[first.id]))
        self.client.post(reverse("song_played", args=["free", second.id]))
        self.assertEqual(sorted(CustomerListenHistory.objects.values_list("song_title", "song_type")),
                         [("First", "free"), ("Second", "free")])

    def test_premium_songs_need_a_plan(self):
        album = self.add_music(free=False)
        song = Song.objects.get()
        Customer.objects.create(**DETAILS)
        self.sign_in()
        pages = [reverse("customer_view_album"), reverse("customer_view_song", args=[album.id]),
                 reverse("customer_view_song_play", args=[song.id])]
        for page in pages:
            self.assertRedirects(self.client.get(page), reverse("customer_view_plans"))
        self.assertEqual(self.client.post(reverse("song_played", args=["premium", song.id])).status_code, 403)
        self.assertNotContains(self.client.get(reverse("customer_home")), song.file.url)
        self.subscribe()
        self.assertContains(self.client.get(pages[0]), "Morning")
        for page in pages[1:]:
            self.assertContains(self.client.get(page), song.file.url)

    def test_playlist_plays_its_songs(self):
        self.add_music(free=False)
        song = Song.objects.get()
        self.sign_in()
        self.subscribe()
        self.client.post(reverse("my_playlists"), {"playlist_name": "Road trip"})
        folder = UserPlaylist.objects.get()
        self.client.post(reverse("add_to_playlist", args=[song.id]), {"playlist_id": folder.id})
        self.assertContains(self.client.get(reverse("view_playlist_songs", args=[folder.id])), song.file.url)

    def test_search_finds_part_of_a_name(self):
        self.add_music()
        for text, found in (("morn", True), ("first", True), ("asha", True), ("zzz", False)):
            with self.subTest(text=text):
                page = self.client.get(reverse("customer_view_free_album"), {"q": text})
                (self.assertContains if found else self.assertNotContains)(page, "Morning")

    def test_back_arrow_shows_everywhere_but_home(self):
        for name in ("index", "customer_view_free_album", "customer_login", "about"):
            page = self.client.get(reverse(name)).content.decode()
            arrow = page.split('class="tm-back"')[1].split(">")[0]
            self.assertIn(f'href="{reverse("index")}"', arrow)
            self.assertEqual(" hidden" in arrow, name == "index", name)
    def test_new_songs_are_listed_by_category(self):
        saved = {"year": "2026", "categories": {name: [{
            "id": 1, "title": name + " song", "singer": "Singer", "released": "2026-01-02", "link": "https://example.com/a",
            "preview": "https://example.com/a.m4a", "cover": "https://example.com/a.jpg"}] for name in ("Telugu", "Indian Pop")}}
        with patch("music_recommendationapp.views.read_new_songs", return_value=saved):
            self.assertContains(self.client.get(reverse("index")), reverse("new_songs", args=["indian-pop"]))
            self.assertContains(self.client.get(reverse("new_songs")), "Telugu song")
            page = self.client.get(reverse("new_songs", args=["indian-pop"]))
            self.assertContains(page, "Indian Pop song")
            self.assertNotContains(page, "Telugu song")
            self.assertEqual(self.client.get(reverse("new_songs", args=["french"])).status_code, 404)
        with patch("music_recommendationapp.views.read_new_songs", return_value={"year": "", "categories": {}}):
            self.assertEqual(self.client.get(reverse("index")).status_code, 200)
            self.assertEqual(self.client.get(reverse("new_songs")).status_code, 404)

    def test_home_page_shows_a_wall_of_covers(self):
        saved = {"year": "2026", "categories": {name: [
            {"id": n, "title": "T", "singer": "S", "link": "l", "preview": "p", "cover": f"https://example.com/{name}{n // 2}.jpg"}
            for n in range(8)] for name in ("A", "B", "C")}}
        with patch("music_recommendationapp.views.read_new_songs", return_value=saved):
            page = self.client.get(reverse("index"))
            self.assertEqual([len(column) for column in page.context["wall"]], [3, 3, 3])
            self.assertContains(page, "has-wall")
            self.assertContains(self.client.get(reverse("new_songs")), 'id="close-full"')
        with patch("music_recommendationapp.views.read_new_songs", return_value={"year": "", "categories": {}}):
            self.assertNotContains(self.client.get(reverse("index")), "has-wall")

    def test_new_song_list_leaves_out_old_foreign_and_remixed_songs(self):
        def song(number, name, released="2026-05-01T00:00:00Z", genre="Telugu"):
            return {"trackId": number, "trackName": name, "artistName": "Singer", "artistId": 1, "releaseDate": released,
                    "primaryGenreName": genre, "collectionName": name, "previewUrl": "p", "trackViewUrl": "v", "artworkUrl100": "c"}
        songs = [song(1, "Fresh"), song(2, "Hit"), song(3, "Hit", "2014-05-01T00:00:00Z"), song(4, "Dream (Lofi)"),
                 song(5, "Pop Star", genre="K-Pop"), song(6, "Tomorrow", "2026-12-30T00:00:00Z")]
        chosen = choose([], songs, "2026", "2026-12-24")
        self.assertEqual({k: [s["title"] for s in v] for k, v in chosen.items()}, {"Telugu": ["Fresh"]})
    def test_missing_music_is_not_found(self):
        self.sign_in("admin@example.com", "admin_email")
        self.sign_in()
        self.subscribe()
        for name in ("play_song", "customer_view_free_song", "customer_view_song", "customer_view_song_play",
                     "add_song", "add_free_song", "view_song", "edit_album", "free_edit_song"):
            with self.subTest(page=name):
                self.assertEqual(self.client.get(reverse(name, args=[999])).status_code, 404)

    def test_part_of_a_song_can_be_requested(self):
        self.add_music()
        name = FreeSong.objects.get().file.name
        request = RequestFactory().get("/", headers={"Range": "bytes=100-199"})
        part = serve_media(request, name)
        self.assertEqual((part.status_code, len(part.content), part["Content-Range"]), (206, 100, "bytes 100-199/2000"))
        beyond = serve_media(RequestFactory().get("/", headers={"Range": "bytes=5000-"}), name)
        self.assertEqual(beyond.status_code, 416)
