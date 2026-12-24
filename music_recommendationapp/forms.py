from django import forms
from django.core.files.uploadedfile import UploadedFile
from django.core.validators import FileExtensionValidator
from django.utils import timezone

from .models import Customer, Contact, Album, Song, Category, FreeAlbum, FreeSong, Subscription, Subscribers,Keyword

MAX_SONG_MB = 30


class CustomerForm(forms.ModelForm):
    adult = forms.BooleanField(error_messages={
        "required": "You must be 18 or older to register. You can still play the free music without an account."})

    class Meta:
        model = Customer
        fields = ["fullname", "email", "password", "mobile", "city"]

class CustomerProfileForm(forms.ModelForm):
    class Meta:
        model = Customer
        fields = ["fullname", "mobile", "city"]

class ContactForm(forms.ModelForm):
    class Meta:
        model = Contact
        fields = "__all__"


class AlbumFields(forms.ModelForm):
    class Meta:
        fields = ["title", "production", "language", "year", "image"]
        labels = {"title": "Album name", "production": "Label or producer", "image": "Cover picture"}
        widgets = {"image": forms.FileInput(attrs={"accept": "image/*"})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["production"].required = self.fields["language"].required = False
        self.fields["year"].min_value = 1900
        self.fields["year"].widget.attrs.update(min=1900, max=2100)
        if self.instance.pk is None:
            self.fields["year"].initial = timezone.localdate().year
        else:
            self.fields["image"].help_text = "Leave empty to keep the current picture."


class SongFields(forms.ModelForm):
    category = forms.CharField(max_length=100, help_text="Pick one or type a new one, such as Folk or Pop.",
                               widget=forms.TextInput(attrs={"list": "categories", "autocomplete": "off"}))
    file = forms.FileField(
        label="Song file", help_text=f"MP3, M4A, WAV or OGG, up to {MAX_SONG_MB} MB.",
        validators=[FileExtensionValidator(["mp3", "m4a", "wav", "ogg"])],
        widget=forms.FileInput(attrs={"accept": ".mp3,.m4a,.wav,.ogg"}))

    class Meta:
        fields = ["file", "title", "singer", "category", "director"]
        labels = {"title": "Song name", "director": "Music director"}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["director"].required = False
        self.fields["singer"].widget = forms.TextInput()
        if self.instance.pk:
            self.fields["file"].help_text += " Leave empty to keep the current song."

    def clean_file(self):
        file = self.cleaned_data["file"]
        if isinstance(file, UploadedFile) and file.size > MAX_SONG_MB * 1024 * 1024:
            raise forms.ValidationError(f"This file is too large. The limit is {MAX_SONG_MB} MB.")
        return file

    def clean_category(self):
        """Use the spelling that is already saved, so Folk and folk stay one category."""
        text = self.cleaned_data["category"]
        saved = Category.objects.filter(category__iexact=text).first()
        return saved.category if saved else text

    def _save_m2m(self):
        super()._save_m2m()
        Category.objects.get_or_create(category=self.instance.category)


class AlbumForm(AlbumFields):
    class Meta(AlbumFields.Meta):
        model = Album


class SongForm(SongFields):
    class Meta(SongFields.Meta):
        model = Song


class CategoryForm(forms.ModelForm):
    class Meta:
        model = Category
        fields = "__all__"

class KeywordForm(forms.ModelForm):
    class Meta:
        model = Keyword
        fields = "__all__"





class FreeAlbumForm(AlbumFields):
    class Meta(AlbumFields.Meta):
        model = FreeAlbum


class FreeSongForm(SongFields):
    class Meta(SongFields.Meta):
        model = FreeSong


class SubscriptionForm(forms.ModelForm):
    class Meta:
        model = Subscription
        fields = "__all__"


class SubscribersForm(forms.ModelForm):
    class Meta:
        model = Subscribers
        fields = ['holder_name', 'bank_name']
