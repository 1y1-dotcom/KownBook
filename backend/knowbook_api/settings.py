from pathlib import Path

from knowbook_api.env_loader import load_default_env_file


BASE_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIR = BASE_DIR.parent / "frontend"
load_default_env_file()

SECRET_KEY = "knowbook-dev-secret-key"
DEBUG = True
ALLOWED_HOSTS = ["127.0.0.1", "localhost"]

INSTALLED_APPS = [
    "django.contrib.contenttypes",
    "knowbook_api",
]

MIDDLEWARE = [
    "knowbook_api.views.cors_middleware",
]

ROOT_URLCONF = "knowbook_api.urls"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
USE_TZ = True

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": BASE_DIR / "db.sqlite3",
    }
}

STATIC_URL = "/src/"
STATICFILES_DIRS = [FRONTEND_DIR]
