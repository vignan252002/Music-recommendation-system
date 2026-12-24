# TuneMatch: Music Recommendation System

A Django web app that suggests songs from a listener's history, saved keywords and mood. **Status: in progress.**

## Features

- **Accounts:** registration, admin approval, login with an email one-time password (OTP), and password reset
- **Recommendations:**
  - by listening history (favourite singers and categories)
  - by saved keywords, matched with TF-IDF and cosine similarity
  - by mood, using DeepFace to detect emotion from a webcam image
- **Music:** a player with a song queue, free and premium albums, search, playlists, listening history and subscription plans
- **New Indian songs:** this year's releases by category, with official previews
- **Privacy:** sign-up is for adults and asks only for needed details, a privacy page says what is saved, and fonts are stored on the site
- **Admin area:** manage customers, albums, songs, categories and plans

## Built with

Python 3.11, Django 5.2, MySQL, scikit-learn, pandas, DeepFace, OpenCV, HTML, CSS, JavaScript and Bootstrap

## Run it on your computer

1. Install Python 3.11 and MySQL. The project expects MySQL on port `3306`; change `PORT` in `music_recommendation/settings.py` if yours is different.
2. Create the database:
   ```sql
   CREATE DATABASE musicc;
   ```
3. Install the packages:
   ```
   python -m venv venv
   venv\Scripts\activate
   pip install -r requirements.txt
   ```
4. Copy `.env.example` to `.env` and fill in your own values. Make a secret key with:
   ```
   python -c "from django.core.management.utils import get_random_secret_key as k; print(k())"
   ```
   Put single quotes around the key in `.env`. `EMAIL_PASSWORD` must be a Gmail app password.
5. Create the tables and start the site:
   ```
   python manage.py migrate
   python manage.py runserver
   ```
6. Open http://127.0.0.1:8000

Songs and album images are not included. Add your own from the admin area.

### Create an admin

Run `python manage.py shell`, then:

```python
from django.contrib.auth.hashers import make_password
from music_recommendationapp.models import Admin
Admin.objects.create(email="you@example.com", password=make_password("choose-a-password"))
```

Sign in at `/admin_login/`.

### Add music

1. Sign in as an admin and choose **New free album** or **New premium album**. Only the name, year and cover picture are needed.
2. Add songs as MP3, M4A, WAV or OGG files, up to 30 MB each. A new category is saved when you type it.

Visitors can play free albums without an account. Premium albums need a plan. Only add songs you own or that are free to share.

### Refresh the new Indian songs page

```
python manage.py update_new_songs
```

This saves a list of this year's Indian songs by category in `new_songs.json`. The page plays the short official previews from the iTunes Search API and links to the full songs. No song files are copied.

### Upgrading an older database

Hash any passwords that are still stored as plain text:

```
python manage.py hash_passwords
```

## Run it online

Set `ONLINE_HOST` in `.env` to the website address. The site then uses SQLite and turns off debug pages. Install the smaller package list:

```
pip install -r requirements-online.txt
```

Mood detection is switched off online because DeepFace is too large for free hosting.

## Run the tests

```
python manage.py test
```

The tests cover registration, login, OTP, passwords, admin access, logout, profile access, subscriptions, adding music and playing it.

## Still to do

- Add payments through a payment provider's test mode (plans are a demo and take no card details)
- Limit the number of wrong OTP attempts
- Add tests for the recommendation features
