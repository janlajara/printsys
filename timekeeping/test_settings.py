"""Explicit isolated PostgreSQL test settings; never migrate the application database."""
from printsys.settings import *
SECRET_KEY = 'timekeeping-isolated-test-key'
DATABASES = {key: dict(value) for key, value in DATABASES.items()}
DATABASES['default']['TEST'] = {'NAME': 'test_timekeeping_phase1_isolated'}
PASSWORD_HASHERS = ['django.contrib.auth.hashers.MD5PasswordHasher']
STATICFILES_STORAGE = 'django.contrib.staticfiles.storage.StaticFilesStorage'
STORAGES = {'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'}, 'staticfiles': {'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage'}}
ALLOWED_HOSTS = ['testserver', 'localhost']
