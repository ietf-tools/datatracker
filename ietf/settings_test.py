# Copyright The IETF Trust 2010-2023, All Rights Reserved
# -*- coding: utf-8 -*-


# Standard settings except we use Postgres and skip migrations, this is
# useful for speeding up tests that depend on the test database, try
# for instance:
#
#   ./manage.py test --settings=settings_test doc.ChangeStateTestCase
#

import atexit
import os
import shutil
import tempfile
from ietf.settings import *                                          # pyflakes:ignore
from ietf.settings import ORIG_AUTH_PASSWORD_VALIDATORS, STORAGES
import debug                            # pyflakes:ignore
debug.debug = True

# Use a different hostname, to catch hardcoded values
IDTRACKER_BASE_URL = "https://postgrestest.ietf.org"

# Workaround to avoid spending minutes stepping through the migrations in
# every test run.  The result of this is to use the 'syncdb' way of creating
# the test database instead of doing it through the migrations.  Taken from
# https://gist.github.com/NotSqrt/5f3c76cd15e40ef62d09

class DisableMigrations(object):
 
    def __contains__(self, item):
        return True
 
    def __getitem__(self, item):
        return None

MIGRATION_MODULES = DisableMigrations()


DATABASES = {
    'default': {
        'HOST': 'db',
        'PORT': '5432',
        'NAME': 'test.db',
        'ENGINE': 'django.db.backends.postgresql',
        'USER': 'django',
        'PASSWORD': 'RkTkDPFnKpko',
        },
    }

# test with a single DB - do not use a DB router
BLOBDB_DATABASE = "default"
DATABASE_ROUTERS = []  # type: ignore

if TEST_CODE_COVERAGE_CHECKER: # pyflakes:ignore
    TEST_CODE_COVERAGE_CHECKER.start()                          # pyflakes:ignore

def tempdir_with_cleanup(**kwargs):
    """Utility to create a temporary dir and arrange cleanup"""
    _dir = tempfile.mkdtemp(**kwargs)
    atexit.register(shutil.rmtree, _dir)
    return _dir


NOMCOM_PUBLIC_KEYS_DIR = tempdir_with_cleanup(suffix="-nomcom-public-keys-dir")

MEDIA_ROOT = tempdir_with_cleanup(suffix="-media")
PHOTOS_DIRNAME = "photo"
PHOTOS_DIR = os.path.join(MEDIA_ROOT, PHOTOS_DIRNAME)
os.mkdir(PHOTOS_DIR)

# Undo any developer-dependent middleware when running the tests
MIDDLEWARE = [ c for c in MIDDLEWARE if not c in DEV_MIDDLEWARE ] # pyflakes:ignore

TEMPLATES[0]['OPTIONS']['context_processors'] = [ p for p in TEMPLATES[0]['OPTIONS']['context_processors'] if not p in DEV_TEMPLATE_CONTEXT_PROCESSORS ] # pyflakes:ignore

REQUEST_PROFILE_STORE_ANONYMOUS_SESSIONS = False

# Override loggers with a safer set in case things go to the log during testing. Specifically,
# make sure there are no syslog loggers that might send things to a real syslog.
LOGGING["loggers"] = {  # pyflakes:ignore
    'django': {
        'handlers': ['debug_console'],
        'level': 'INFO',
    },
    'django.request': {
        'handlers': ['debug_console'],
        'level': 'ERROR',
    },
    'django.server': {
        'handlers': ['django.server'],
        'level': 'INFO',
    },
    'django.security': {
        'handlers': ['debug_console', ],
        'level': 'INFO',
    },
    'oidc_provider': {
        'handlers': ['debug_console', ],
        'level': 'DEBUG',
    },
    'datatracker': {
        'handlers': ['debug_console'],
        'level': 'INFO',
    },
    'celery': {
        'handlers': ['debug_console'],
        'level': 'INFO',
    },
}

# Restore AUTH_PASSWORD_VALIDATORS if they were reset in settings_local
try:
    AUTH_PASSWORD_VALIDATORS = ORIG_AUTH_PASSWORD_VALIDATORS
except NameError:
    pass

# Use InMemoryStorage for red bucket, reef bucket, and r2-rfc storages
STORAGES["red_bucket"] = {
    "BACKEND": "django.core.files.storage.InMemoryStorage",
    "OPTIONS": {"location": "red_bucket"},
}
STORAGES["reef_bucket"] = {
    "BACKEND": "django.core.files.storage.InMemoryStorage",
    "OPTIONS": {"location": "reef_bucket"},
}
STORAGES["r2-rfc"] = {
    "BACKEND": "django.core.files.storage.InMemoryStorage",
    "OPTIONS": {"location": "r2-rfc"},
}

# Keep idnits3 from looking documents up on the real Datatracker and RFC Editor site when a
# test submission runs the checkers
IDSUBMIT_IDNITS3_OFFLINE = True
