import sys
from pathlib import Path

import config

BASE_DIR = Path(__file__).resolve().parent.parent

SECRET_KEY = config.SECRET_KEY
DEBUG = getattr(config, 'DEBUG', False)
ALLOWED_HOSTS = config.ALLOWED_HOSTS
# Ask DNS whether an address's domain can receive mail before booking or mailing it (sales.services
# .email_domain_dead). Off locally and in tests, where example.com addresses are the fixtures.
CHECK_EMAIL_DNS = getattr(config, 'CHECK_EMAIL_DNS', not DEBUG and 'test' not in sys.argv[1:2])

BACKEND_URL = config.BACKEND_URL.rstrip('/')
SITE_URLS = [u.rstrip('/') for u in config.SITE_URLS]
PUBLIC_API_KEYS = config.PUBLIC_API_KEYS
SECRET_API_KEYS = getattr(config, 'SECRET_API_KEYS', [])
STRIPE_PUBLISHABLE_KEY = getattr(config, 'STRIPE_PUBLISHABLE_KEY', '')
STRIPE_SECRET_KEY = getattr(config, 'STRIPE_SECRET_KEY', '')
STRIPE_WEBHOOK_SECRET = getattr(config, 'STRIPE_WEBHOOK_SECRET', '')
NOTIFY_EMAILS = getattr(config, 'NOTIFY_EMAILS', [])
# Forms whose alert goes to named people instead of NOTIFY_EMAILS. Menu suggestions go to Andrew and John
# (owner, 2026-11-30).
FORM_NOTIFY_EMAILS = getattr(config, 'FORM_NOTIFY_EMAILS', {
    'menu-feedback': ['andrew@iguanacomedy.com', 'john@iguanacomedy.com'],
})
# Forms a guest can send without an email address: somebody at a table telling us what the bar lacks.
OPTIONAL_EMAIL_FORMS = getattr(config, 'OPTIONAL_EMAIL_FORMS', {'menu-feedback'})
# Who hears when the /chat/ agent's Claude account is signed out on the server (only a person can sign it back in;
# hello@ forwards to Andrew, who holds the account's phone, and John).
CHAT_ALERT_EMAILS = getattr(config, 'CHAT_ALERT_EMAILS', ['hello@iguanacomedy.com'])
# Where a reply to a newsletter should land. Receipts and sign-in codes keep the no-reply From and no Reply-To.
MARKETING_REPLY_TO = getattr(config, 'MARKETING_REPLY_TO', '')
# While this file exists, `send_whats_on --send` refuses (the owner's pause). Survives deploys, unlike the crontab.
NEWSLETTER_HOLD_FILE = getattr(config, 'NEWSLETTER_HOLD_FILE', '/var/lib/iguana/newsletter-hold')
# Meta Conversions API: the only way Meta learns a ticket sold, since checkout is an iframe on this domain and a
# pixel on the marketing site cannot see it. Blank means conversions simply are not reported; see crm/meta_capi.py.
META_PIXEL_ID = getattr(config, 'META_PIXEL_ID', '')
META_CAPI_TOKEN = getattr(config, 'META_CAPI_TOKEN', '')
# Read-only Marketing API access, for the spend half of /stats/. A cron fetches it; no request path calls Meta.
META_ADS_TOKEN = getattr(config, 'META_ADS_TOKEN', '')
META_AD_ACCOUNT = getattr(config, 'META_AD_ACCOUNT', 'act_178760798664478')
# The paid-show autopilot's ceiling per show (crm/show_ads.py), in centavos; SHOW_AD_CAPS = {slug: cents} per show.
SHOW_AD_CAP_CENTS = getattr(config, 'SHOW_AD_CAP_CENTS', 200000)
SHOW_AD_CAPS = getattr(config, 'SHOW_AD_CAPS', {})
# Set only while watching Test Events in Events Manager; it keeps those events out of the real dataset.
META_TEST_EVENT_CODE = getattr(config, 'META_TEST_EVENT_CODE', '')
# TikTok's twin of the above (crm/tiktok_events.py). Blank means TikTok is simply not told.
TIKTOK_PIXEL_ID = getattr(config, 'TIKTOK_PIXEL_ID', '')
TIKTOK_EVENTS_TOKEN = getattr(config, 'TIKTOK_EVENTS_TOKEN', '')
TIKTOK_TEST_EVENT_CODE = getattr(config, 'TIKTOK_TEST_EVENT_CODE', '')
# Google Ads (account 647-214-7650, docs/google-ads.md). Public identifiers, not secrets, so they default here
# rather than waiting on config.py. The order page fires the conversion in the browser, with enhanced conversions.
GOOGLE_ADS_ID = getattr(config, 'GOOGLE_ADS_ID', 'AW-18621389344')
GOOGLE_ADS_PURCHASE_LABEL = getattr(config, 'GOOGLE_ADS_PURCHASE_LABEL', 'aQ0mCKXjvscdEKC0r69F')        # Compra
GOOGLE_ADS_RESERVATION_LABEL = getattr(config, 'GOOGLE_ADS_RESERVATION_LABEL', '5DdDCKjjvscdEKC0r69F')  # Reservar cita

# store.iguanacomedy.com (backend/store): merch made to order by Printful. Without a token the pages show but sell nothing.
STORE_URL = getattr(config, 'STORE_URL', 'https://store.iguanacomedy.com').rstrip('/')
PRINTFUL_API_TOKEN = getattr(config, 'PRINTFUL_API_TOKEN', '')
# Crea tu Playera prints the shirts that ship inside Mexico (store/creatuplayera.py). Empty: Printful makes everything.
CTP_REF_ID = getattr(config, 'CTP_REF_ID', '')
CTP_API_KEY = getattr(config, 'CTP_API_KEY', '')
STORE_REPLY_TO = getattr(config, 'STORE_REPLY_TO', 'hello@iguanacomedy.com')
STORE_ALERT_EMAILS = getattr(config, 'STORE_ALERT_EMAILS', ['john@iguanacomedy.com'])

# DB-IP City Lite (.mmdb) for contact and order locations; see crm/geo.py. Blank or missing file = no lookups.
GEOIP_DB = getattr(config, 'GEOIP_DB', '')
# /drop/ (api/drop_views.py): an upload-only page for the owner's business documents. No PIN, no page.
DROP_PIN = getattr(config, 'DROP_PIN', '')
DROP_DIR = getattr(config, 'DROP_DIR', str(BASE_DIR / 'drop'))
# /comic/ (api/comic_views.py): comedians' photos and clips, one folder per submission, never served by nginx.
COMICS_DIR = getattr(config, 'COMICS_DIR', str(BASE_DIR / 'comics'))
# What the owner hands the /chat/ agent (assistant/files.py): chat attachments and /upload/'s "For the site".
CHAT_FILES_DIR = getattr(config, 'CHAT_FILES_DIR', str(BASE_DIR / 'chat-files'))
# /videos/ (api/videos_views.py): the web copies and posters of uploaded videos, served by nginx at SITE_VIDEOS_URL.
# Outside backend/media on purpose: the weekly media tarball keeps eight copies, and videos would fill the disk.
SITE_VIDEOS_DIR = getattr(config, 'SITE_VIDEOS_DIR', str(BASE_DIR / 'site-videos'))
SITE_VIDEOS_URL = '/site-videos/'
# The AI clip finder (catalog/clips.py): faster-whisper on this box's CPU. `small` handles English and Spanish at
# about real time on two cores; the model downloads into CLIPS_WHISPER_DIR on first use.
CLIPS_WHISPER_MODEL = getattr(config, 'CLIPS_WHISPER_MODEL', 'small')
CLIPS_WHISPER_DIR = getattr(config, 'CLIPS_WHISPER_DIR', None)
CLIPS_WHISPER_THREADS = getattr(config, 'CLIPS_WHISPER_THREADS', 2)

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'catalog',
    'crm',
    'sales',
    'api',
    'pos',
    'assistant',
    'store',
]

MIDDLEWARE = [
    'api.middleware.CorsMiddleware',
    'api.middleware.TranslateErrorsMiddleware',
    'api.middleware.DropQuotedAgentPostsMiddleware',
    'django.middleware.security.SecurityMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
]

ROOT_URLCONF = 'iguana.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR / 'templates'],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'iguana.wsgi.application'

DATABASES = {
    'default': config.DATABASE or {
        'ENGINE': 'django.db.backends.sqlite3',
        'NAME': BASE_DIR / 'db.sqlite3',
    }
}

AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator'},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]

LANGUAGE_CODE = 'en-us'
TIME_ZONE = 'America/Cancun'
USE_I18N = True
USE_TZ = True

STATIC_URL = '/static/'
STATIC_ROOT = BASE_DIR / 'staticfiles'
# Self-hosted fonts for the checkout, order and check-in pages (same files as the site; no Google Fonts).
STATICFILES_DIRS = [BASE_DIR / 'static']
MEDIA_URL = '/media/'
MEDIA_ROOT = BASE_DIR / 'media'

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'
DATA_UPLOAD_MAX_MEMORY_SIZE = 10 * 1024 * 1024

DEFAULT_FROM_EMAIL = config.DEFAULT_FROM_EMAIL
SERVER_EMAIL = config.DEFAULT_FROM_EMAIL
EMAIL_BACKEND = getattr(config, 'EMAIL_BACKEND', 'django.core.mail.backends.smtp.EmailBackend')
EMAIL_HOST = getattr(config, 'EMAIL_HOST', 'localhost')
EMAIL_PORT = getattr(config, 'EMAIL_PORT', 25)

# Behind nginx with TLS terminated there
SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
CSRF_TRUSTED_ORIGINS = [BACKEND_URL, STORE_URL] + SITE_URLS
if not DEBUG:
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_CONTENT_TYPE_NOSNIFF = True

LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'handlers': {'console': {'class': 'logging.StreamHandler'}},
    'root': {'handlers': ['console'], 'level': 'WARNING'},
    # The ad platforms' "accepted" lines are INFO: without them a quiet log cannot tell working from silent.
    'loggers': {name: {'level': 'INFO'} for name in ('crm.tiktok_events', 'crm.meta_capi')},
}
