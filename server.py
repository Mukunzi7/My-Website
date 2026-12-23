#!/usr/bin/env python3
"""70Scholar MVP: landing + authentication + opportunities + builder workspace + funding marketplace.
Run: python3 server.py  then open http://127.0.0.1:8080
Install dependencies with: python3 -m pip install -r requirements.txt
"""
from __future__ import annotations
import base64, hashlib, html, io, json, ipaddress, math, mimetypes, os, re, secrets, socket, sqlite3, ssl, sys, smtplib, threading, time, urllib.request, warnings, http.client, xml.etree.ElementTree as ET
from decimal import Decimal, InvalidOperation
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from http import cookies
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from email.message import EmailMessage
from email.parser import BytesParser
from email import policy
from PIL import Image, ImageOps
from contextlib import contextmanager
from typing import Any
from urllib.parse import parse_qs, quote, unquote, urlparse, urlencode, urljoin

import pg_compat
import private_storage
import growth_content
import google_oauth

DB_INTEGRITY_ERRORS = (sqlite3.IntegrityError,) + ((pg_compat.psycopg.IntegrityError,) if pg_compat.psycopg else ())
DATABASE_URL = os.environ.get('DATABASE_URL', '').strip()
PG_SCHEMA = 'scholar_data'

ROOT = Path(__file__).resolve().parent
DB_PATH = Path(os.environ.get("DB_PATH", str(ROOT / "edubridge.sqlite3")))
STATIC_DIR = ROOT / "static"
# Only these public ownership-verification files are served at the website root.
# Do not expose arbitrary repository files through these endpoints.
GOOGLE_VERIFICATION_FILE = 'googleea85c8724f1d2440.html'
GOOGLE_VERIFICATION_PATH = '/' + GOOGLE_VERIFICATION_FILE
BING_VERIFICATION_FILE = 'BingSiteAuth.xml'
BING_VERIFICATION_PATH = '/' + BING_VERIFICATION_FILE
UPLOAD_DIR = Path(os.environ.get("UPLOAD_DIR", str(ROOT / "uploads")))
HOST = os.environ.get("HOST", "0.0.0.0")
PORT = int(os.environ.get("PORT", "8080"))
APP_NAME = "70Scholar"
APP_VERSION = "v29-users-google-exams"
# Identify the Railway live handover build without invalidating unchanged,
# versioned static assets in visitors' browsers.
APP_BUILD = "railway-live-handover-v1"
# A small, static collection avoids third-party requests on every page view.
# Text is the public-domain World English Bible Protestant edition, as published
# by eBible.org; each passage retains a link to the original chapter and verse.
DAILY_VERSES = tuple(json.loads((ROOT / 'data' / 'bible_daily_verses.json').read_text(encoding='utf-8'))['verses'])
RWANDA_TIME = ZoneInfo('Africa/Kigali')
COMPANY_NAME = "Nexus Company Ltd"
APP_TAGLINE = "Find the opportunity. Show the build. Start the conversation."
OWNER_ADMIN_EMAIL = os.environ.get("ADMIN_EMAIL", "honoremukunzi6@gmail.com").strip().lower()
ADMIN_EMAIL_ALLOWLIST = ("honoremukunzi6@gmail.com",)
if OWNER_ADMIN_EMAIL not in ADMIN_EMAIL_ALLOWLIST:
    OWNER_ADMIN_EMAIL = ADMIN_EMAIL_ALLOWLIST[0]
SESSION_COOKIE = "edubridge_session"
# JSON uploads are base64-buffered; bound file sizes and concurrency before reading.
# A fixed 10 MiB limit is below Supabase Free's 50 MB per-file cap and protects
# the small Render instance. Slideshow photos have their own lower bound.
MAX_UPLOAD_BYTES = 10 * 1024 * 1024
MAX_PROFILE_UPLOAD_BYTES = 10 * 1024 * 1024
MAX_UPLOAD_REQUEST_BYTES = 4 * ((MAX_UPLOAD_BYTES + 2) // 3) + 16 * 1024
UPLOAD_SLOTS = threading.BoundedSemaphore(2)
CLOUD_STORAGE = None  # Set only after server-side credentials and a private bucket are verified.
# Separate limits for public slideshow pictures.
MAX_SLIDE_UPLOAD_BYTES = 8 * 1024 * 1024
MAX_SLIDE_REQUEST_BYTES = MAX_SLIDE_UPLOAD_BYTES + 256 * 1024
MAX_SLIDE_PIXELS = 36_000_000
MAX_SLIDES = 80
MAX_SLIDE_STORAGE_BYTES = 100 * 1024 * 1024

RSS_SOURCES = [
    "https://www.opportunitiesforafricans.com/feed/",
    "https://www.globalsouthopportunities.com/feed/",
]
# Words cycled by the homepage typewriter animation.
TYPEWRITER_WORDS = [
    "Scholarships", "Internships", "Competitions", "Pre-university courses",
    "University exam prep", "Grants", "Project funding", "Student applications",
    "Mentorship", "Marketplace", "Research opportunities", "A future you can build",
]
# Auto-import is stored in the DB so the owner can toggle it from /admin.
AUTO_SYNC_INTERVAL_SECONDS = 1800
# Pages reachable without an account. Everything else requires sign-in.
PUBLIC_GET_PATHS = {"/", "/login", "/signup", "/verify-email", "/forgot-password",
                    "/reset-password", "/robots.txt", "/sitemap.xml", "/version", "/slide-image", "/favicon.ico",
                    '/auth/google/start', '/auth/google/callback',
                    GOOGLE_VERIFICATION_PATH, BING_VERIFICATION_PATH, *growth_content.PUBLIC_CONTENT_PATHS}
PUBLIC_POST_PATHS = {"/login", "/signup", "/verify-email", "/forgot-password", "/reset-password"}
ACCOUNT_TYPES = ["Student", "Parent / Guardian", "Teacher / Mentor", "Employer / Organisation", "Other"]
FEATURED_PROGRAMS = [
 {"title":"Yale Young African Scholars (YYAS) 2027","type":"Summer program","provider":"Yale University","country":"Africa / online + Rwanda","level":"African secondary students aged 14-18 in grades 10-11","deadline":"2027-01-20","url":"https://africanscholars.yale.edu/admissions","summary":"Tuition-free university prep and leadership programme for African secondary school students. Includes a 6-day online college-prep workshop and a 9-day residential leadership summit in Rwanda.","tags":"YYAS, Yale, Africa, Rwanda, leadership, free"},
 {"title":"Yale Young Global Scholars (YYGS) 2027","type":"Summer program","provider":"Yale University","country":"USA / global","level":"High school sophomores and juniors aged 16-18","deadline":"2027-01-06","url":"https://globalscholars.yale.edu/","summary":"Two-week residential academic programme at Yale for students worldwide, with need-based financial aid up to full tuition.","tags":"YYGS, Yale, global, summer, financial aid"},
 {"title":"Research Science Institute (RSI) 2027","type":"Research program","provider":"Center for Excellence in Education, MIT & Stanford","country":"USA","level":"High school juniors (rising seniors), 16+","deadline":"2026-12-11","url":"https://www.cee.org/programs/research-science-institute","summary":"Six-week, cost-free research programme for top STEM students. In 2027, around 100 scholars attend MIT and 50 attend Stanford. Check official application requirements and fees.","tags":"RSI, MIT, Stanford, research, STEM, free"},
 {"title":"MITES Summer (MIT)","type":"Summer program","provider":"Massachusetts Institute of Technology","country":"USA","level":"US grade 11 students","deadline":"See official page","url":"https://mites.mit.edu/discover-mites/mites-summer/","summary":"Free six-week residential STEM enrichment at MIT for high school juniors from underrepresented and underserved communities.","tags":"MIT, MITES, STEM, free, US"},
 {"title":"Summer Science Program (SSP)","type":"Research program","provider":"SSP International","country":"USA","level":"High school juniors aged 15-19","deadline":"See official page","url":"https://ssp.org/","summary":"Five-week residential research in astrophysics, biochemistry, genomics or synthetic chemistry. Co-sponsored by MIT.","tags":"SSP, research, astrophysics, genomics"},
 {"title":"Simons Summer Research Program","type":"Research program","provider":"Stony Brook University","country":"USA","level":"High school juniors, 16+, school nomination required","deadline":"See official page","url":"https://www.stonybrook.edu/simons/","summary":"Six-week mentored research in science, maths or engineering with Stony Brook faculty, ending in a research poster.","tags":"Simons, Stony Brook, research, STEM"},
 {"title":"QuestBridge National College Match","type":"Scholarship","provider":"QuestBridge","country":"USA","level":"High-achieving low-income high school seniors","deadline":"See official page","url":"https://www.questbridge.org/apply-to-college/programs/national-college-match","summary":"Full four-year scholarships worth over $360,000 to 55 top US colleges for high-achieving students from low-income backgrounds.","tags":"QuestBridge, scholarship, USA, full ride"},
 {"title":"Mastercard Foundation Scholars Program","type":"Scholarship","provider":"Mastercard Foundation","country":"Africa / global","level":"African students, undergraduate and masters","deadline":"See official page","url":"https://mastercardfdn.org/en/what-we-do/our-programs/mastercard-foundation-scholars-program/","summary":"Fully funded scholarships and leadership development for talented, service-oriented young Africans at partner universities worldwide.","tags":"Mastercard, scholarship, Africa, fully funded"},
 {"title":"African Leadership Academy (ALA)","type":"Scholarship","provider":"African Leadership Academy","country":"South Africa / Africa","level":"African students aged 16-19","deadline":"See official page","url":"https://www.africanleadershipacademy.org/","summary":"Two-year pre-university programme in leadership, entrepreneurship and African studies with need-based financial aid.","tags":"ALA, leadership, entrepreneurship, Africa"},
 {"title":"Mastercard Foundation Scholars at Cambridge","type":"Scholarship","provider":"University of Cambridge","country":"UK","level":"African students applying for a master's degree","deadline":"See official page","url":"https://www.mastercardfoundation.fund.cam.ac.uk/","summary":"Fully funded master's scholarships for talented young Africans, covering tuition and a monthly maintenance allowance.","tags":"Cambridge, Mastercard, masters, fully funded"},
 {"title":"Chevening Scholarship","type":"Scholarship","provider":"UK Foreign, Commonwealth & Development Office","country":"UK","level":"Graduates with an undergraduate degree and at least two years of work experience","deadline":"See official page","url":"https://www.chevening.org/scholarships/","summary":"Fully funded one-year master's scholarship at any UK university for future leaders from Chevening-eligible countries. Applicants choose three eligible courses and commit to returning home for two years.","tags":"Chevening, UK, masters, leadership, fully funded"},
 {"title":"Rhodes Scholarship","type":"Scholarship","provider":"Rhodes Trust / University of Oxford","country":"UK","level":"Outstanding graduates applying for full-time postgraduate study at Oxford","deadline":"See official page","url":"https://www.rhodeshouse.ox.ac.uk/scholarships/the-rhodes-scholarship/","summary":"The world's oldest international graduate scholarship: covers Oxford course fees and provides an annual stipend for postgraduate study. Eligibility and deadlines vary by constituency.","tags":"Rhodes, Oxford, postgraduate, leadership"},
 {"title":"Fulbright Foreign Student Program","type":"Scholarship","provider":"U.S. Department of State / IIE","country":"USA","level":"Non-U.S. graduates applying for a U.S. master's or PhD","deadline":"See official page","url":"https://foreign.fulbrightonline.org/about/foreign-student-program","summary":"About 4,000 grants each year for international students to pursue graduate study or research in the United States. Applications are administered by the Fulbright commission or U.S. embassy in each home country.","tags":"Fulbright, USA, masters, PhD, research"},
 {"title":"Gates Cambridge Scholarship","type":"Scholarship","provider":"Gates Cambridge Trust","country":"UK","level":"Non-UK citizens applying for an eligible Cambridge postgraduate course","deadline":"See official page","url":"https://www.gatescambridge.org/apply/","summary":"Full-cost postgraduate scholarships at Cambridge for academically outstanding applicants from outside the UK who show leadership potential and a commitment to improving lives.","tags":"Gates Cambridge, UK, postgraduate, fully funded"},
 {"title":"Erasmus Mundus Joint Masters","type":"Scholarship","provider":"European Union / Erasmus+","country":"Europe / global","level":"Bachelor's graduates or final-year bachelor's students worldwide","deadline":"See official page","url":"https://erasmus-plus.ec.europa.eu/opportunities/individuals/students/erasmus-mundus-joint-masters","summary":"One- to two-year joint master's degrees taught across several universities, with competitive full scholarships covering participation costs, travel, visa and living allowance. Most applications open October–January.","tags":"Erasmus Mundus, Europe, masters, scholarship"},
 {"title":"DAAD Development-Related Postgraduate Courses (EPOS)","type":"Scholarship","provider":"German Academic Exchange Service (DAAD)","country":"Germany","level":"Graduates from developing countries with at least two years of relevant work experience","deadline":"See official page","url":"https://www2.daad.de/deutschland/stipendium/datenbank/en/21148-scholarship-database/?detail=50076777","summary":"Fully funded master's and doctoral scholarships in development-related fields at German universities. Deadlines vary by course; applications go directly to the chosen programme.","tags":"DAAD, Germany, EPOS, development, masters, PhD"},
]

# Official programme pages checked 2 November 2026. Where the next cycle has not
# been published, explicitly say so rather than presenting a previous intake as open.
SUMMER_BOOTCAMPS = [
 {"title":"Isomo Academy Summer Bootcamp","type":"Summer bootcamp","provider":"Isomo / Bridge2Rwanda","country":"Rwanda","level":"Students in Rwanda currently in Senior 4 or an equivalent grade; confirm equivalence","deadline":"2026 applications closed; 2027 to be announced","url":"https://www.isomo-rw.com/application-isomo-academy/","summary":"A free residential bootcamp in English, critical thinking, digital skills, leadership and university preparation. The 2026 application is closed; check the official page for the next intake.","tags":"Isomo, Bridge2Rwanda, Rwanda, English, college prep, leadership, free, summer"},
 {"title":"Light4Refugee Scholars Summer Bootcamp","type":"Summer bootcamp","provider":"Light4Refugee","country":"Rwanda","level":"Refugee youth; past sessions included Senior 6 students and recent graduates; confirm current criteria","deadline":"2026 session passed; check next intake","url":"https://light4refugee.org/programs","summary":"A residential university-preparation and entrepreneurship bootcamp. Light4Refugee describes its iLaunch programme as free for eligible students; confirm the next camp's costs, eligibility and dates with the organiser.","tags":"Light4Refugee, Rwanda, refugees, university preparation, leadership, summer"},
 {"title":"Nexus Camp Kigali","type":"Summer bootcamp","provider":"Nexus Camp","country":"Kigali, Rwanda","level":"2026 eligibility: students aged 18–20; check 2027 criteria","deadline":"Spring 2027; date to be announced","url":"https://nexuscamp.app/","summary":"A discussion-based camp on reasoning, decision-making and learning. The 2026 camp covered accommodation, meals and materials; the organiser says 2027 applications open in spring. Verify 2027 costs and dates.","tags":"Nexus Camp, Rwanda, Kigali, reasoning, science, summer"},
 {"title":"ALA Engineering Leadership Program 2027","type":"Summer bootcamp","provider":"African Leadership Academy / Chevron","country":"South Africa / Africa","level":"High school students aged 15–18 interested in STEM","deadline":"Applications expected early 2027; verify","url":"https://www.africanleadershipacademy.org/programs/short-programs/","summary":"Engineering, problem-solving and leadership for African students, scheduled for 28 June–11 July 2027. The organiser says applications open in early 2027; check fees and requirements.","tags":"ALA, Chevron, Africa, engineering, STEM, leadership, summer"},
 {"title":"ALA Global Scholars Program 2027","type":"Summer bootcamp","provider":"African Leadership Academy","country":"Johannesburg, South Africa","level":"Students aged 13–19 from around the world","deadline":"See official page","url":"https://www.africanleadershipacademy.org/programs/short-programs/","summary":"Explore or Engage leadership programmes, June–August 2027. Paid: African-resident tuition is US $2,800 for Explore or $4,250 for Engage. ALA also lists a $25 application fee and $500 deposit; confirm terms and any aid.","tags":"ALA, Global Scholars, Africa, leadership, entrepreneurship, paid, summer"},
]
FEATURED_PROGRAMS.extend(SUMMER_BOOTCAMPS)

PREUNI_COURSES = [
    {"title":"Academic English for University","category":"Pre-university","level":"Secondary → University","duration":"8 weeks","summary":"Essay writing, academic reading, citation, and presentation skills for university study.","topics":["Academic vocabulary","Essay structure","Referencing","Seminar speaking"]},
    {"title":"Foundation Mathematics","category":"Pre-university","level":"Secondary → University","duration":"10 weeks","summary":"Algebra, functions, trigonometry and introductory calculus to bridge into STEM degrees.","topics":["Algebra","Functions","Trigonometry","Limits"]},
    {"title":"Introduction to Programming (Python)","category":"Pre-university","level":"Beginner","duration":"12 weeks","summary":"A practical first course in computational thinking and Python for future CS applicants.","topics":["Variables","Loops","Functions","Data structures"]},
    {"title":"Study Skills & Research Methods","category":"Pre-university","level":"All levels","duration":"6 weeks","summary":"How to plan a research project, evaluate sources, manage time, and write a literature review.","topics":["Research questions","Source evaluation","Note-taking","Time management"]},
    {"title":"Physics & Chemistry Bridge","category":"Pre-university","level":"Secondary → University","duration":"10 weeks","summary":"Core lab concepts and problem solving for engineering and health-science applicants.","topics":["Mechanics","Electricity","Stoichiometry","Lab reporting"]},
    {"title":"University Application Masterclass","category":"Pre-university","level":"Final-year students","duration":"4 weeks","summary":"Personal statements, choosing courses, references, and building a portfolio that stands out.","topics":["Personal statement","Course selection","Portfolio","References"]},
]
# Direct links to exam providers, not 70Scholar-hosted courses or enrolments.
# AP and IB exams may require registration through a school; A-Level awarding
# bodies differ, so identify each board instead of pretending there is one.
EXAM_PREP = [
    {'title':'SAT', 'category':'University entrance', 'provider':'College Board',
     'summary':'Official SAT dates, test centres, fees and registration.',
     'url':'https://satsuite.collegeboard.org/sat/registration'},
    {'title':'ACT', 'category':'University entrance', 'provider':'ACT',
     'summary':'Official registration information for testing outside the United States.',
     'url':'https://global.act.org/content/global/en/products-and-services/the-act-non-us/registration.html'},
    {'title':'IELTS', 'category':'English language', 'provider':'IELTS',
     'summary':'Official information about choosing and booking an IELTS test.',
     'url':'https://ielts.org/take-a-test/booking-your-test'},
    {'title':'TOEFL iBT', 'category':'English language', 'provider':'ETS',
     'summary':'Official instructions for registering for the TOEFL iBT test.',
     'url':'https://www.ets.org/toefl/test-takers/ibt/register/how-to-register.html'},
    {'title':'AP exams', 'category':'School examinations', 'provider':'College Board',
     'summary':'Official AP class and exam registration guidance. Ask your AP coordinator about registration.',
     'url':'https://apstudents.collegeboard.org/how-to-join-ap-class-section'},
    {'title':'IB Diploma Programme', 'category':'School examinations', 'provider':'International Baccalaureate',
     'summary':'Official IB assessment information. IB schools register their students for examinations.',
     'url':'https://ibo.org/programmes/diploma-programme/assessment-and-exams/'},
    {'title':'Cambridge International AS & A Level', 'category':'School examinations', 'provider':'Cambridge International',
     'summary':'Official Cambridge International qualifications and assessment information.',
     'url':'https://www.cambridgeinternational.org/programmes-and-qualifications/cambridge-advanced/cambridge-international-as-and-a-levels/'},
    {'title':'Pearson Edexcel International A Level', 'category':'School examinations', 'provider':'Pearson',
     'summary':'Official Pearson Edexcel International A Level qualifications information.',
     'url':'https://qualifications.pearson.com/en/qualifications/edexcel-international-advanced-levels.html'},
]

def choose_app_base_url(env=None):
    """Prefer the owner's URL, then Render's trusted public URL, never a request Host."""
    env = os.environ if env is None else env
    explicit = (env.get('APP_BASE_URL') or '').strip().rstrip('/')
    render_url = (env.get('RENDER_EXTERNAL_URL') or '').strip().rstrip('/')
    return explicit or render_url or f'http://{HOST}:{PORT}'


APP_BASE_URL = choose_app_base_url()
SMTP_HOST = os.environ.get("SMTP_HOST", "")
SMTP_PORT = int(os.environ.get("SMTP_PORT", "587"))
SMTP_USER = os.environ.get("SMTP_USER", "")
SMTP_PASSWORD = os.environ.get("SMTP_PASSWORD", "")
SMTP_FROM = os.environ.get("SMTP_FROM", SMTP_USER or "noreply@70scholar.local")
SMTP_TLS = os.environ.get("SMTP_TLS", "1") != "0"
# Keep email API keys in private environment variables, never in code or logs.
BIRD_API_KEY = os.environ.get("BIRD_API_KEY", "")
BIRD_FROM = os.environ.get("BIRD_FROM", "onboarding@messagebird.dev")
BIRD_REGION = os.environ.get("BIRD_REGION", "")
BREVO_API_KEY = os.environ.get("BREVO_API_KEY", "").strip()
BREVO_FROM = os.environ.get("BREVO_FROM", "").strip()
# Explicit selection is required for Brevo. An unset selector preserves the
# existing Bird-then-SMTP behavior. A bad or incomplete choice fails closed.
EMAIL_PROVIDER = os.environ.get("EMAIL_PROVIDER", "").strip().lower()
# Optional server-only credentials. Never send the secret to a browser or log.
# Explicit enablement and an optional test allowlist let the owner stage setup.
GOOGLE_SIGNIN_ENABLED = os.environ.get('GOOGLE_SIGNIN_ENABLED', '').strip().lower() == 'true'
GOOGLE_CLIENT_ID = os.environ.get('GOOGLE_CLIENT_ID', '').strip()
GOOGLE_CLIENT_SECRET = os.environ.get('GOOGLE_CLIENT_SECRET', '').strip()
GOOGLE_SIGNIN_TEST_EMAILS = os.environ.get('GOOGLE_SIGNIN_TEST_EMAILS', '').strip()
GOOGLE_STATE_COOKIE = 'scholar_google_state'
GOOGLE_FLOW_SECONDS = 600
HELPLINE_PHONE = os.environ.get("HELPLINE_PHONE", "+250 783 958 599").strip()
HELPLINE_EMAIL = os.environ.get("HELPLINE_EMAIL", "honoremukunzi6@gmail.com").strip()


def selected_email_provider() -> str:
    if EMAIL_PROVIDER:
        return EMAIL_PROVIDER if EMAIL_PROVIDER in ('brevo', 'bird', 'smtp') else 'invalid'
    if BIRD_API_KEY:
        return 'bird'
    if SMTP_HOST:
        return 'smtp'
    return 'none'


def email_configuration_ready() -> bool:
    provider = selected_email_provider()
    if provider == 'brevo':
        return bool(BREVO_API_KEY and BREVO_FROM)
    if provider == 'bird':
        return bool(BIRD_API_KEY)
    if provider == 'smtp':
        return bool(SMTP_HOST)
    return False


# Accounts require actual email verification or an explicit owner access grant.
# Environment variables are loaded once at startup; changes require a restart.
EMAIL_ENABLED = email_configuration_ready()
MAIL_OUTBOX = ROOT / "mail_outbox.log"

def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def is_public_https_url(value: str) -> bool:
    """Reject obviously unsafe link bases without claiming to verify DNS or ownership."""
    try:
        if (not value or any(ord(c) < 32 or c.isspace() for c in value) or
                '?' in value or '#' in value):
            return False
        parsed = urlparse(value)
        host = (parsed.hostname or '').lower().rstrip('.')
        # This app serves authentication routes at the site root. Accessing .port
        # also rejects malformed and out-of-range ports before a link is sent.
        port = parsed.port
        if (parsed.scheme != 'https' or not host or parsed.username is not None or
                parsed.password is not None or parsed.path not in ('', '/') or
                parsed.netloc.endswith(':') or (port is not None and port < 1)):
            return False
        if host == 'localhost' or host.endswith(('.localhost', '.local', '.invalid', '.test')):
            return False
        try:
            return ipaddress.ip_address(host).is_global
        except ValueError:
            # Do not mistake malformed numeric IPv4 addresses for public hostnames.
            if re.fullmatch(r'[0-9.]+', host):
                return False
            ascii_host = host.encode('idna').decode('ascii')
            labels = ascii_host.split('.')
            return (len(ascii_host) <= 253 and len(labels) >= 2 and
                    all(re.fullmatch(r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?', label)
                        for label in labels))
    except (TypeError, ValueError, UnicodeError):
        return False


def is_railway_deployment() -> bool:
    """Recognize Railway's own runtime markers, not a browser-supplied Host."""
    return any((os.environ.get(key) or '').strip() for key in (
        'RAILWAY_ENVIRONMENT_ID', 'RAILWAY_PROJECT_ID',
        'RAILWAY_SERVICE_ID', 'RAILWAY_DEPLOYMENT_ID'))


def require_secure_cookie(headers) -> bool:
    """Hosted Railway and Render sessions must never be sent over plain HTTP."""
    return (is_railway_deployment() or os.environ.get('RENDER', '').lower() == 'true'
            or (headers.get('X-Forwarded-Proto', '') or '').lower() == 'https')


def background_workers_enabled() -> bool:
    """Require an explicit Railway handover choice; preserve other hosts' behavior."""
    if not is_railway_deployment():
        return True
    value = (os.environ.get('BACKGROUND_WORKERS_ENABLED') or '').strip().lower()
    if value not in ('true', 'false'):
        raise RuntimeError('Set BACKGROUND_WORKERS_ENABLED to true or false on Railway.')
    return value == 'true'


def validate_railway_deployment() -> None:
    """Refuse unsafe Railway configuration before any database access."""
    if not is_railway_deployment():
        return
    if not DATABASE_URL:
        raise RuntimeError('A persistent DATABASE_URL is required on Railway; never use the temporary local database for a hosted site.')
    explicit = (os.environ.get('APP_BASE_URL') or '').strip().rstrip('/')
    if not explicit or explicit != APP_BASE_URL or not is_public_https_url(explicit):
        raise RuntimeError('Set APP_BASE_URL to the public HTTPS Railway site root before deployment.')
    background_workers_enabled()  # Require an explicit choice before any DB access.


def verify_existing_railway_database() -> None:
    """Refuse a database missing expected data before initialization writes.

    The owner and core tables are necessary, but not sufficient, evidence of the
    intended project. Operators must still check the supplied credentials.
    """
    if not is_railway_deployment():
        return
    message = ('Cannot verify the existing 70Scholar database; check the live '
               'connection and project before retrying.')
    try:
        schema = pg_compat._schema(PG_SCHEMA)
        tables = ('users', 'opportunities', 'slideshow_photos', 'cloud_object_links', 'storage_cleanup_queue')
        sql = 'SELECT ' + ', '.join('to_regclass(%s) IS NOT NULL AS "' + t + '"' for t in tables)
        with pg_compat._connect(DATABASE_URL) as conn:
            conn.execute('SET TRANSACTION READ ONLY')
            found = conn.execute(sql, tuple(schema + '.' + t for t in tables)).fetchone()
            if not found or not all(found.get(t) for t in tables):
                raise RuntimeError(message)
            owner = conn.execute('SELECT EXISTS (SELECT 1 FROM "' + schema + '".users '
                                 'WHERE lower(email)=lower(%s)) AS owner_exists',
                                 (OWNER_ADMIN_EMAIL,)).fetchone()
            if not owner or not owner.get('owner_exists'):
                raise RuntimeError(message)
    except RuntimeError:
        raise
    except Exception:
        # Do not expose connection strings, passwords or table contents in logs.
        raise RuntimeError(message) from None


def google_test_allowlist():
    """None = invalid configuration; empty = public; otherwise exact test emails."""
    if not GOOGLE_SIGNIN_TEST_EMAILS:
        return frozenset()
    addresses = [part.strip().lower() for part in GOOGLE_SIGNIN_TEST_EMAILS.split(',')]
    if (len(addresses) > 100 or any(len(address) > 180 or not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+', address)
                                   for address in addresses)):
        return None
    return frozenset(addresses)


def google_signin_ready() -> bool:
    # Require an explicit switch and operator-controlled HTTPS root, never Host.
    return (GOOGLE_SIGNIN_ENABLED and is_public_https_url(APP_BASE_URL) and
            google_test_allowlist() is not None and
            google_oauth.valid_client_settings(GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET))


def google_redirect_uri() -> str:
    return APP_BASE_URL.rstrip('/') + '/auth/google/callback'


def email_setup_diagnostics() -> dict:
    """Return only non-secret configuration categories; this does not test delivery."""
    provider, sender, region = selected_email_provider(), 'none', 'not_applicable'
    restricted_smtp_port = False
    if provider == 'brevo':
        sender = 'custom' if BREVO_FROM else 'missing'
    elif provider == 'bird':
        sender = ('sandbox' if BIRD_FROM.strip().lower() == 'onboarding@messagebird.dev'
                  else 'custom' if BIRD_FROM.strip() else 'missing')
        chosen = BIRD_REGION.strip().lower()
        key_region = ('us1' if BIRD_API_KEY.startswith('bk_us1_') else
                      'eu1' if BIRD_API_KEY.startswith('bk_eu1_') else '')
        if chosen and chosen not in ('us1', 'eu1'):
            region = 'invalid'
        elif chosen and key_region and chosen != key_region:
            region = 'mismatch'
        else:
            region = 'not_checked'
    elif provider == 'smtp':
        sender = ('missing' if not SMTP_FROM.strip() or SMTP_FROM.strip().lower().endswith('.local')
                  else 'custom')
        restricted_smtp_port = (os.environ.get('RENDER', '').lower() == 'true' and
                                SMTP_PORT in (25, 465, 587))
    return {'provider': provider, 'sender_mode': sender, 'bird_region': region,
            'configuration_ready': email_configuration_ready(),
            'public_https_link': is_public_https_url(APP_BASE_URL),
            'render_smtp_restricted_port': restricted_smtp_port,
            'railway_smtp_restricted': provider == 'smtp' and is_railway_deployment(),
            'checked_at': now_iso()}


def require_valid_email_link_base() -> None:
    # Local development may use HTTP; hosted account links must not.
    if (os.environ.get('RENDER', '').lower() == 'true' or is_railway_deployment()) and not is_public_https_url(APP_BASE_URL):
        raise RuntimeError('A public HTTPS APP_BASE_URL is required for account emails.')


def search_site_base_url() -> str:
    """Use the configured site root, never the request Host, for search URLs."""
    value = APP_BASE_URL.rstrip('/')
    try:
        if not value or any(ord(c) < 32 or c.isspace() for c in value) or any(c in value for c in ('?', '#', '\\')):
            return ''
        parsed = urlparse(value)
        port = parsed.port  # Raises on malformed or out-of-range ports.
        if (parsed.scheme not in ('http', 'https') or not parsed.hostname or parsed.username is not None or
                parsed.password is not None or parsed.path not in ('', '/') or parsed.netloc.endswith(':') or
                (port is not None and port < 1)):
            return ''
        if (os.environ.get('RENDER', '').lower() == 'true' or is_railway_deployment()) and not is_public_https_url(value):
            return ''
        return value
    except (TypeError, ValueError, UnicodeError):
        return ''


def e(value: Any) -> str:
    return html.escape("" if value is None else str(value), quote=True)

def money(value: Any) -> str:
    try: amount = float(value or 0)
    except Exception: amount = 0
    return f"${amount:,.2f}"

def slugify_filename(name: str) -> str:
    name = unquote(name or "upload.bin").strip().replace("\\", "/").split("/")[-1]
    name = re.sub(r"[^A-Za-z0-9._-]+", "-", name).strip(".-")
    return name[:120] or "upload.bin"

@contextmanager
def db():
    """Open durable PostgreSQL when configured, otherwise local SQLite for development."""
    if DATABASE_URL:
        # Fail closed if the remote store is unavailable; never fall back silently.
        conn = pg_compat.Connection(DATABASE_URL, PG_SCHEMA)
    else:
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def configure_cloud_storage():
    """Fail closed when a hosted PostgreSQL deployment lacks private storage."""
    url = os.environ.get('SUPABASE_URL', '').strip()
    secret = os.environ.get('SUPABASE_SECRET_KEY', '').strip()
    bucket = os.environ.get('SUPABASE_STORAGE_BUCKET', '').strip()
    if not any((url, secret, bucket)):
        if is_railway_deployment() or (os.environ.get('RENDER', '').lower() == 'true' and DATABASE_URL):
            raise RuntimeError('A private Supabase Storage bucket must be configured before deployment.')
        return None
    if not all((url, secret, bucket)):
        raise RuntimeError('The private Supabase Storage configuration is incomplete.')
    client = private_storage.PrivateBucket(url, secret, bucket)
    client.verify_private()
    return client


def queue_storage_cleanup(conn, key: str, delay_minutes: int = 0):
    when = (datetime.now(timezone.utc) + timedelta(minutes=delay_minutes)).isoformat(timespec='seconds')
    conn.execute('INSERT INTO storage_cleanup_queue(object_key,not_before) VALUES(?,?) '
                 'ON CONFLICT(object_key) DO UPDATE SET not_before=excluded.not_before', (key, when))


def reserve_and_upload(key: str, content: bytes, mime: str):
    """Reserve a cleanup record before upload; a crash cannot lose its tracking row."""
    if CLOUD_STORAGE is None:
        return False
    CLOUD_STORAGE.verify_private()  # refuses new uploads if the bucket was made public
    with db() as conn:
        queue_storage_cleanup(conn, key, delay_minutes=15)
    CLOUD_STORAGE.put(key, content, mime)
    return True


def link_cloud_object(conn, kind: str, record_key: str, key: str, size: int):
    conn.execute('INSERT INTO cloud_object_links(kind,record_key,object_key,object_size) VALUES(?,?,?,?)',
                 (kind, record_key, key, size))
    # Link and reservation deletion commit together: if the transaction fails,
    # the queued object is eventually deleted instead of silently orphaned.
    conn.execute('DELETE FROM storage_cleanup_queue WHERE object_key=?', (key,))


def retire_cloud_link(conn, kind: str, record_key: str):
    row = conn.execute('SELECT object_key FROM cloud_object_links WHERE kind=? AND record_key=?',
                       (kind, record_key)).fetchone()
    if row:
        queue_storage_cleanup(conn, row['object_key'])
        conn.execute('DELETE FROM cloud_object_links WHERE kind=? AND record_key=?', (kind, record_key))


def retire_cloud_media(conn, where_clause: str, params):
    # Call only with one of the fixed, internal WHERE clauses below.
    if where_clause not in ('owner_id=?', 'project_id=?', 'owner_id=? AND project_id IS NULL AND storage_key<>?'):
        raise ValueError('Invalid media cleanup scope')
    for row in conn.execute('SELECT storage_key FROM media_objects WHERE ' + where_clause, params).fetchall():
        retire_cloud_link(conn, 'media', row['storage_key'])


def read_cloud_or_database(kind: str, record_key: str, database_data, limit: int) -> bytes:
    with db() as conn:
        link = conn.execute('SELECT object_key,object_size FROM cloud_object_links WHERE kind=? AND record_key=?',
                            (kind, record_key)).fetchone()
    if not link:
        return bytes(database_data)
    if CLOUD_STORAGE is None or not 0 < link['object_size'] <= limit:
        raise private_storage.StorageError('Private storage is unavailable.')
    data = CLOUD_STORAGE.get(link['object_key'], limit)
    if len(data) != link['object_size']:
        raise private_storage.StorageError('Private storage object has an unexpected size.')
    return data


def process_storage_cleanup():
    """Retry one queued deletion; lock against concurrent pointer finalization."""
    if CLOUD_STORAGE is None:
        return
    with db() as conn:
        conn.execute('BEGIN IMMEDIATE')
        row = conn.execute('SELECT object_key FROM storage_cleanup_queue WHERE not_before<=? ORDER BY not_before LIMIT 1',
                           (now_iso(),)).fetchone()
        if not row:
            return
        key = row['object_key']
        if conn.execute('SELECT 1 FROM cloud_object_links WHERE object_key=?', (key,)).fetchone():
            conn.execute('DELETE FROM storage_cleanup_queue WHERE object_key=?', (key,))
            return
        try:
            CLOUD_STORAGE.delete(key)
        except private_storage.StorageError:
            # Retain and defer this item so one failing deletion cannot starve
            # other queued removals. Do not log object keys or filenames.
            queue_storage_cleanup(conn, key, delay_minutes=5)
            print('Private storage cleanup will be retried.', file=sys.stderr)
            return
        conn.execute('DELETE FROM storage_cleanup_queue WHERE object_key=?', (key,))


def storage_cleanup_worker():
    while True:
        try:
            process_storage_cleanup()
        except Exception:
            print('Private storage cleanup unavailable; will retry.', file=sys.stderr)
        time.sleep(30)

OPPORTUNITY_SEEDS = [
 {"type":"Scholarship","title":"University of Rwanda Mastercard Foundation Scholars Program 2026/2027","provider":"University of Rwanda + Mastercard Foundation","country":"Rwanda / Africa","level":"Master's students, African citizens","deadline":"2026-08-22","url":"https://www.opportunitiesforafricans.com/university-of-rwanda-mastercard-foundation-scholars-program-2026-2027-for-young-africans/","summary":"Fully funded master's scholarships at the University of Rwanda, with tuition, mentoring, leadership development, and internships. Verify final eligibility on the official portal before applying.","tags":"rwanda,mastercard,graduate,fully-funded,stem,leadership","source":"Opportunities for Africans, published 2026-07-29"},
 {"type":"Internship","title":"African Union Internship Program 2026","provider":"African Union","country":"AU member states / Ethiopia","level":"Students and recent graduates","deadline":"2026-12-31","url":"https://www.globalsouthopportunities.com/2026/07/06/internship-106/","summary":"Professional experience across African Union departments for students and recent graduates from AU Member States. Good fit for policy, governance, research, communications, and development interests.","tags":"africa,internship,policy,governance,recent-graduate","source":"Global South Opportunities, published 2026-07-06"},
 {"type":"Internship","title":"World Bank Group Pioneers Internship Program 2026/2027","provider":"World Bank Group","country":"Global / remote and office roles vary","level":"Undergraduate and postgraduate students","deadline":"2026-08-12","url":"https://www.opportunitiesforafricans.com/world-bank-group-wbg-pioneers-internship-program-fall-winter-cycle-for-undergraduate-postgraduate-students/","summary":"Structured internship exposure to World Bank Group operations and corporate support functions. Check the official WBG application page from the listing.","tags":"internship,world-bank,development,undergraduate,postgraduate","source":"Opportunities for Africans, published 2026-07-15"},
 {"type":"Competition","title":"AI for SDGs Global Youth AI Future Innovation Competition 2026","provider":"United Nations University Global AI Network","country":"Global","level":"Young innovators, researchers, entrepreneurs, teams","deadline":"2026-09-15","url":"https://www.globalsouthopportunities.com/2026/07/31/global-168/","summary":"Global AI innovation competition focused on education, AI literacy, and SDG impact, with staged judging and a final in Macau.","tags":"ai,sdgs,education,innovation,global,competition","source":"Global South Opportunities, published 2026-07-31"},
 {"type":"Grant","title":"Competition for Youth-Led Projects 2026–2027","provider":"WMO/APFM, GWP/IDMP, Water Youth Network","country":"Global","level":"Youth-led student / young professional projects","deadline":"2026-08-31","url":"https://www.opportunitiesforafricans.com/competition-for-youth-led-projects-2026-2027/","summary":"Two CHF 3,000 awards plus expert support for youth-led flood and drought resilience projects. Strong fit for climate, water, early warning, and community resilience ideas.","tags":"grant,climate,water,youth-led,community,resilience","source":"Opportunities for Africans, published 2026-07-31"},
 {"type":"Grant","title":"Africa-Europe Youth Spaces Grant Program","provider":"Africa-Europe Youth Academy","country":"Selected African countries","level":"Youth-led or youth-focused organisations","deadline":"2026-08-07","url":"https://www2.fundsforngos.org/innovation/open-call-for-africa-europe-youth-spaces-grant-program/amp/","summary":"Grant funding, capacity building, and technical support for youth spaces. Round 1 can provide €10,000, with higher follow-on support for top performers. Check country eligibility before investing time.","tags":"grant,youth,organisation,capacity-building,africa-europe","source":"fundsforNGOs, published 2026-07-30"},
 {"type":"Hackathon","title":"GirlCode Pan-African Hackathon 2026","provider":"GirlCode","country":"Botswana, South Africa, Kenya, Tanzania, Uganda, Ghana","level":"Young women developers and female tech founders","deadline":"2026-09-01","url":"https://www.bizcommunity.com/article/girlcode-opens-applications-for-2026-pan-african-hackathon-064455a","summary":"Pan-African coding, fintech, and AI hackathon expanding to include female technology founders. Event dates vary by country from August to September 2026.","tags":"hackathon,women-in-tech,africa,ai,fintech,founders","source":"Bizcommunity, published 2026-07-08"}
]
DEMO_PROJECTS = [
 {"title":"Solar Homework Hub","category":"Education + Clean Energy","summary":"A low-cost solar charging and evening study station for rural secondary students.","details":"Prototype includes a bill of materials, 3D-printable housing notes, and an operations plan for a school club. Looking for early funders and pilot schools.","goal_amount":1200,"price":0,"asset_url":"","demo_url":"","repo_url":"","status":"public"},
 {"title":"Kinyarwanda Revision Cards App","category":"Mobile App","summary":"A flashcard app that helps lower-secondary students revise science terms in Kinyarwanda and English.","details":"MVP screens are ready. The team is raising funds for content review, Android packaging, and school testing.","goal_amount":800,"price":15,"asset_url":"","demo_url":"","repo_url":"","status":"public"}
]

def hash_password(password: str, salt_b64: str | None = None):
    if salt_b64 is None:
        salt_b64 = base64.b64encode(secrets.token_bytes(16)).decode("ascii")
        digest = hashlib.pbkdf2_hmac("sha256", password.encode(), base64.b64decode(salt_b64), 240_000)
        return salt_b64, base64.b64encode(digest).decode("ascii")
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), base64.b64decode(salt_b64), 240_000)
    return base64.b64encode(digest).decode("ascii")

def verify_password(password: str, salt: str, expected: str) -> bool:
    return secrets.compare_digest(hash_password(password, salt), expected)

def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()

def bird_api_host() -> str:
    """Return the correct Bird API host for the key region."""
    region = (BIRD_REGION or "").strip().lower()
    if not region:
        if BIRD_API_KEY.startswith("bk_eu1_"):
            region = "eu1"
        else:
            region = "us1"
    if region not in ('us1', 'eu1'):
        raise ValueError('BIRD_REGION must be us1 or eu1.')
    return f"https://{region}.platform.bird.com/v1/email/messages"

class _NoEmailApiRedirect(urllib.request.HTTPRedirectHandler):
    """Never forward an email API credential to a redirected host."""
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def send_email(to_email: str, subject: str, body: str, html_body: str | None = None) -> None:
    """Submit to exactly one configured provider; acceptance is not inbox delivery."""
    provider = selected_email_provider()
    if not email_configuration_ready():
        raise RuntimeError('Selected email provider is not configured.')
    if provider == 'brevo':
        payload = {
            'sender': {'name': '70Scholar', 'email': BREVO_FROM},
            'replyTo': {'email': BREVO_FROM},
            'to': [{'email': to_email}],
            'subject': subject,
            'textContent': body,
            # Brevo documents htmlContent as required for non-template sends.
            'htmlContent': html_body or '<p>' + e(body).replace('\n', '<br>') + '</p>',
        }
        req = urllib.request.Request(
            'https://api.brevo.com/v3/smtp/email',
            data=json.dumps(payload).encode('utf-8'),
            headers={'api-key': BREVO_API_KEY, 'Content-Type': 'application/json',
                     'Accept': 'application/json'},
            method='POST',
        )
        opener = urllib.request.build_opener(_NoEmailApiRedirect())
        with opener.open(req, timeout=15) as resp:
            # Brevo's 201 means accepted, not necessarily delivered.
            if resp.status not in (200, 201, 202):
                raise RuntimeError(f'Brevo email API returned status {resp.status}')
        return
    if provider == 'bird':
        payload = {
            "from": BIRD_FROM,
            "to": [to_email],
            "subject": subject,
            "text": body,
            "html": html_body or "<p>" + e(body).replace("\n", "<br>") + "</p>",
            "category": "transactional", "track_opens": False, "track_clicks": False,
        }
        data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            bird_api_host(),
            data=data,
            headers={
                "Authorization": f"Bearer {BIRD_API_KEY}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            # Bird returns 202 Accepted when it accepts the email for delivery.
            if resp.status not in (200, 201, 202):
                raise RuntimeError(f"Bird email API returned status {resp.status}")
        return
    if provider == 'smtp':
        msg = EmailMessage()
        msg["From"] = SMTP_FROM
        msg["To"] = to_email
        msg["Subject"] = subject
        msg.set_content(body)
        if html_body:
            msg.add_alternative(html_body, subtype="html")
        with smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=12) as smtp:
            if SMTP_TLS:
                smtp.starttls()
            if SMTP_USER:
                smtp.login(SMTP_USER, SMTP_PASSWORD)
            smtp.send_message(msg)
    else:
        raise RuntimeError('Email delivery is not configured.')

def create_email_token(user_id: int, purpose: str, hours: int = 24, *, as_code: bool = False) -> str:
    # Brevo codes have 128 bits of randomness. Their hash, not the code, is stored.
    # Existing long URL tokens remain valid and retain their previous format.
    token = secrets.token_hex(16).upper() if as_code else secrets.token_urlsafe(36)
    expires = datetime.now(timezone.utc) + timedelta(hours=hours)
    with db() as conn:
        conn.execute("DELETE FROM email_tokens WHERE user_id=? AND purpose=?", (user_id, purpose))
        conn.execute("INSERT INTO email_tokens(user_id,token_hash,purpose,created_at,expires_at) VALUES(?,?,?,?,?)", (user_id, token_hash(token), purpose, now_iso(), expires.isoformat(timespec="seconds")))
    return token


def normalize_email_code(value: str) -> str:
    # Allow a pasted or typed, grouped code without weakening its 128-bit secret.
    if not isinstance(value, str) or len(value) > 100:
        return ''
    normalized = re.sub(r'[\s-]+', '', value).upper()
    return normalized if re.fullmatch(r'[0-9A-F]{32}', normalized) else ''


def display_email_code(value: str) -> str:
    return '-'.join(value[i:i + 4] for i in range(0, len(value), 4))


def send_verification_email(user_id: int, email: str, name: str) -> None:
    if not EMAIL_ENABLED:
        raise RuntimeError('Email delivery is not configured.')
    require_valid_email_link_base()
    if selected_email_provider() == 'brevo':
        code = display_email_code(create_email_token(user_id, 'verify_email', 48, as_code=True))
        page = f'{APP_BASE_URL}/verify-email'
        # A tracked Brevo URL must not contain the bearer secret. The provider
        # still receives the message body, including the code, to deliver it.
        text = (f'Hi {name},\n\nWelcome to 70Scholar. Your email verification code is:\n\n{code}\n\n'
                f'Open {page} and enter the code. It expires in 48 hours. '
                'Do not share your code. If you did not create this account, ignore this email.\n\n70Scholar')
        html_msg = (f'<p>Hi {e(name)},</p><p>Welcome to 70Scholar. Your email verification code is:</p>'
                    f'<p><strong>{e(code)}</strong></p><p><a href="{e(page)}">Open 70Scholar verification</a> '
                    'and enter the code. It expires in 48 hours. Do not share your code.</p>'
                    '<p>If you did not create this account, ignore this email.</p><p>70Scholar</p>')
    else:
        token = create_email_token(user_id, 'verify_email', 48)
        link = f'{APP_BASE_URL}/verify-email?token={token}'
        text = f'Hi {name},\n\nWelcome to 70Scholar. Please verify your email address using this link:\n\n{link}\n\nIf you did not create this account, ignore this email.\n\n70Scholar'
        html_msg = f"<p>Hi {e(name)},</p><p>Welcome to 70Scholar. Please verify your email address:</p><p><a href='{e(link)}'>Verify my email</a></p><p>If you did not create this account, ignore this email.</p><p>70Scholar</p>"
    send_email(email, 'Verify your 70Scholar email', text, html_msg)


def send_password_reset_email(user_id: int, email: str, name: str) -> None:
    if not EMAIL_ENABLED:
        raise RuntimeError('Email delivery is not configured.')
    require_valid_email_link_base()
    if selected_email_provider() == 'brevo':
        code = display_email_code(create_email_token(user_id, 'password_reset', 2, as_code=True))
        page = f'{APP_BASE_URL}/reset-password'
        text = (f'Hi {name},\n\nYour 70Scholar password reset code is:\n\n{code}\n\n'
                f'Open {page} and enter the code. It expires in 2 hours. '
                'Do not share your code. If you did not request a reset, ignore this email.\n\n70Scholar')
        html_msg = (f'<p>Hi {e(name)},</p><p>Your 70Scholar password reset code is:</p>'
                    f'<p><strong>{e(code)}</strong></p><p><a href="{e(page)}">Open 70Scholar password reset</a> '
                    'and enter the code. It expires in 2 hours. Do not share your code.</p>'
                    '<p>If you did not request a reset, ignore this email.</p><p>70Scholar</p>')
    else:
        token = create_email_token(user_id, 'password_reset', 2)
        link = f'{APP_BASE_URL}/reset-password?token={token}'
        text = f'Hi {name},\n\nUse this link to reset your 70Scholar password. It expires in 2 hours:\n\n{link}\n\nIf you did not ask for this, ignore this email.\n\n70Scholar'
        html_msg = f"<p>Hi {e(name)},</p><p>Use this link to reset your 70Scholar password. It expires in 2 hours:</p><p><a href='{e(link)}'>Reset my password</a></p><p>If you did not ask for this, ignore this email.</p><p>70Scholar</p>"
    send_email(email, 'Reset your 70Scholar password', text, html_msg)

def init_db() -> None:
    # Defense in depth: direct calls must not create a throwaway Railway database.
    if is_railway_deployment() and not DATABASE_URL:
        raise RuntimeError('A persistent DATABASE_URL is required on Railway; never use the temporary local database for a hosted site.')
    if os.environ.get('RENDER', '').lower() == 'true' and not DATABASE_URL:
        # Never silently start an empty ephemeral database on Render. SQLite is
        # allowed only when both the DB and legacy uploads are on a mounted disk.
        mount = Path(os.environ.get('PERSISTENT_DISK_MOUNT', '/var/data')).resolve()
        if not (mount.is_mount() and DB_PATH.resolve().is_relative_to(mount)
                and UPLOAD_DIR.resolve().is_relative_to(mount)):
            raise RuntimeError('Persistent storage is required on Render: configure DATABASE_URL or a mounted disk for both DB_PATH and UPLOAD_DIR.')
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True); STATIC_DIR.mkdir(parents=True, exist_ok=True)
    if DATABASE_URL:
        pg_compat.ensure_private_schema(DATABASE_URL, PG_SCHEMA)
    with db() as conn:
        conn.executescript('''
        CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY AUTOINCREMENT,name TEXT NOT NULL,email TEXT NOT NULL UNIQUE COLLATE NOCASE,password_hash TEXT NOT NULL,salt TEXT NOT NULL,role TEXT NOT NULL DEFAULT 'student',email_verified INTEGER NOT NULL DEFAULT 0,profile_photo_url TEXT NOT NULL DEFAULT '',created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS sessions(token_hash TEXT PRIMARY KEY,user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,csrf TEXT NOT NULL,created_at TEXT NOT NULL,expires_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS opportunities(id INTEGER PRIMARY KEY AUTOINCREMENT,type TEXT NOT NULL,title TEXT NOT NULL UNIQUE,provider TEXT NOT NULL,country TEXT NOT NULL,level TEXT NOT NULL,deadline TEXT NOT NULL,url TEXT NOT NULL,summary TEXT NOT NULL,tags TEXT NOT NULL DEFAULT '',source TEXT NOT NULL DEFAULT '',created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS projects(id INTEGER PRIMARY KEY AUTOINCREMENT,user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,title TEXT NOT NULL,category TEXT NOT NULL,summary TEXT NOT NULL,details TEXT NOT NULL,goal_amount REAL NOT NULL DEFAULT 0,price REAL NOT NULL DEFAULT 0,asset_url TEXT NOT NULL DEFAULT '',demo_url TEXT NOT NULL DEFAULT '',repo_url TEXT NOT NULL DEFAULT '',mobile_money_name TEXT NOT NULL DEFAULT '',mobile_money_number TEXT NOT NULL DEFAULT '',mobile_money_network TEXT NOT NULL DEFAULT '',payout_notes TEXT NOT NULL DEFAULT '',status TEXT NOT NULL DEFAULT 'draft',created_at TEXT NOT NULL,updated_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS assets(id INTEGER PRIMARY KEY AUTOINCREMENT,user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,filename TEXT NOT NULL,stored_path TEXT NOT NULL,external_url TEXT NOT NULL DEFAULT '',mime TEXT NOT NULL,size INTEGER NOT NULL,created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS pledges(id INTEGER PRIMARY KEY AUTOINCREMENT,project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,name TEXT NOT NULL,email TEXT NOT NULL,amount REAL NOT NULL,message TEXT NOT NULL DEFAULT '',status TEXT NOT NULL DEFAULT 'pledged',created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS bookmarks(user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,opportunity_id INTEGER NOT NULL REFERENCES opportunities(id) ON DELETE CASCADE,created_at TEXT NOT NULL,PRIMARY KEY(user_id,opportunity_id));
        CREATE TABLE IF NOT EXISTS payments(id INTEGER PRIMARY KEY AUTOINCREMENT,pledge_id INTEGER NOT NULL REFERENCES pledges(id) ON DELETE CASCADE,provider TEXT NOT NULL,reference TEXT NOT NULL,status TEXT NOT NULL DEFAULT 'pending',checkout_url TEXT NOT NULL DEFAULT '',created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS sync_logs(id INTEGER PRIMARY KEY AUTOINCREMENT,source TEXT NOT NULL,imported INTEGER NOT NULL DEFAULT 0,message TEXT NOT NULL DEFAULT '',created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS email_tokens(id INTEGER PRIMARY KEY AUTOINCREMENT,user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,token_hash TEXT NOT NULL UNIQUE,purpose TEXT NOT NULL,created_at TEXT NOT NULL,expires_at TEXT NOT NULL,used_at TEXT NOT NULL DEFAULT '');
        CREATE TABLE IF NOT EXISTS moderation_logs(id INTEGER PRIMARY KEY AUTOINCREMENT,project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,admin_id INTEGER REFERENCES users(id) ON DELETE SET NULL,action TEXT NOT NULL,note TEXT NOT NULL DEFAULT '',created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS project_messages(id INTEGER PRIMARY KEY AUTOINCREMENT,project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,name TEXT NOT NULL,email TEXT NOT NULL,message TEXT NOT NULL,created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY,value TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS slideshow_photos(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            bundled_path TEXT NOT NULL DEFAULT '',
            data BLOB,
            caption TEXT NOT NULL DEFAULT '',
            position INTEGER NOT NULL,
            created_at TEXT NOT NULL,
            CHECK ((bundled_path <> '' AND data IS NULL) OR (bundled_path = '' AND data IS NOT NULL))
        );
        CREATE TABLE IF NOT EXISTS feed_sources(id INTEGER PRIMARY KEY AUTOINCREMENT,url TEXT NOT NULL UNIQUE,added_at TEXT NOT NULL,last_fetched TEXT NOT NULL DEFAULT '',enabled INTEGER NOT NULL DEFAULT 1);
        CREATE TABLE IF NOT EXISTS opportunity_submissions(id INTEGER PRIMARY KEY AUTOINCREMENT,user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,type TEXT NOT NULL,title TEXT NOT NULL,provider TEXT NOT NULL,country TEXT NOT NULL,level TEXT NOT NULL,deadline TEXT NOT NULL,url TEXT NOT NULL,summary TEXT NOT NULL,tags TEXT NOT NULL DEFAULT '',status TEXT NOT NULL DEFAULT 'pending',created_at TEXT NOT NULL,reviewed_at TEXT NOT NULL DEFAULT '');
        CREATE TABLE IF NOT EXISTS course_enrolments(id INTEGER PRIMARY KEY AUTOINCREMENT,user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,course_key TEXT NOT NULL,kind TEXT NOT NULL,created_at TEXT NOT NULL,UNIQUE(user_id,course_key,kind));
        CREATE TABLE IF NOT EXISTS media_objects(storage_key TEXT PRIMARY KEY,owner_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,project_id INTEGER REFERENCES projects(id) ON DELETE CASCADE,mime TEXT NOT NULL,data BLOB NOT NULL,created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS cloud_object_links(kind TEXT NOT NULL,record_key TEXT NOT NULL,object_key TEXT NOT NULL UNIQUE,object_size INTEGER NOT NULL,PRIMARY KEY(kind,record_key));
        CREATE TABLE IF NOT EXISTS storage_cleanup_queue(object_key TEXT PRIMARY KEY,not_before TEXT NOT NULL);
        -- Additive tables: never rewrite existing accounts, opportunities or saved items.
        CREATE TABLE IF NOT EXISTS opportunity_checks(
            opportunity_id INTEGER PRIMARY KEY REFERENCES opportunities(id) ON DELETE CASCADE,
            checked_at TEXT NOT NULL, checked_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
            availability TEXT NOT NULL CHECK (availability IN ('open','closed','unknown')),
            deadline_snapshot TEXT NOT NULL, url_snapshot TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS application_tracker(
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            opportunity_id INTEGER NOT NULL REFERENCES opportunities(id) ON DELETE CASCADE,
            status TEXT NOT NULL CHECK (status IN ('saved','preparing','applied','awaiting')),
            reminder_days INTEGER NOT NULL DEFAULT 0 CHECK (reminder_days IN (0,1,3,7,14)),
            updated_at TEXT NOT NULL, PRIMARY KEY(user_id,opportunity_id));
        CREATE TABLE IF NOT EXISTS success_stories(
            id TEXT PRIMARY KEY, story TEXT NOT NULL, created_at TEXT NOT NULL,
            created_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
            consent_attested INTEGER NOT NULL CHECK (consent_attested=1),
            verified_attested INTEGER NOT NULL CHECK (verified_attested=1));
        -- Google identities are bound by the stable provider subject, never by
        -- email alone. Existing sessions/accounts are not modified by migration.
        CREATE TABLE IF NOT EXISTS google_identities(
            subject TEXT PRIMARY KEY, user_id INTEGER NOT NULL UNIQUE REFERENCES users(id) ON DELETE CASCADE,
            email_snapshot TEXT NOT NULL, created_at TEXT NOT NULL,
            origin TEXT NOT NULL CHECK (origin IN ('google_signup','linked_existing')));
        CREATE TABLE IF NOT EXISTS google_session_proofs(
            token_hash TEXT PRIMARY KEY REFERENCES sessions(token_hash) ON DELETE CASCADE,
            subject TEXT NOT NULL REFERENCES google_identities(subject) ON DELETE CASCADE);
        CREATE TABLE IF NOT EXISTS google_auth_states(
            state_hash TEXT PRIMARY KEY, verifier TEXT NOT NULL, nonce TEXT NOT NULL,
            flow TEXT NOT NULL CHECK (flow IN ('login','link')),
            bound_user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
            bound_session_hash TEXT NOT NULL DEFAULT '', expires_at TEXT NOT NULL);
        CREATE INDEX IF NOT EXISTS google_auth_states_expiry ON google_auth_states(expires_at);
        CREATE UNIQUE INDEX IF NOT EXISTS users_email_lower_unique ON users(lower(email));''')
        # Lightweight migrations for older local SQLite files.
        for col, ddl in {
            "mobile_money_name": "ALTER TABLE projects ADD COLUMN mobile_money_name TEXT NOT NULL DEFAULT ''",
            "mobile_money_number": "ALTER TABLE projects ADD COLUMN mobile_money_number TEXT NOT NULL DEFAULT ''",
            "mobile_money_network": "ALTER TABLE projects ADD COLUMN mobile_money_network TEXT NOT NULL DEFAULT ''",
            "payout_notes": "ALTER TABLE projects ADD COLUMN payout_notes TEXT NOT NULL DEFAULT ''",
            "email_verified": "ALTER TABLE users ADD COLUMN email_verified INTEGER NOT NULL DEFAULT 0",
            "profile_photo_url": "ALTER TABLE users ADD COLUMN profile_photo_url TEXT NOT NULL DEFAULT ''",
            "external_url": "ALTER TABLE assets ADD COLUMN external_url TEXT NOT NULL DEFAULT ''",
            "platform_fee": "ALTER TABLE pledges ADD COLUMN platform_fee REAL NOT NULL DEFAULT 0",
            "creator_amount": "ALTER TABLE pledges ADD COLUMN creator_amount REAL NOT NULL DEFAULT 0",
            "auto_description": "ALTER TABLE opportunities ADD COLUMN auto_description TEXT NOT NULL DEFAULT ''",
            "account_type": "ALTER TABLE users ADD COLUMN account_type TEXT NOT NULL DEFAULT ''",
            "career": "ALTER TABLE users ADD COLUMN career TEXT NOT NULL DEFAULT ''",
            "education_level": "ALTER TABLE users ADD COLUMN education_level TEXT NOT NULL DEFAULT ''",
            "source_mode": "ALTER TABLE opportunity_submissions ADD COLUMN source_mode TEXT NOT NULL DEFAULT 'manual'",
            "fetched_summary": "ALTER TABLE opportunity_submissions ADD COLUMN fetched_summary TEXT NOT NULL DEFAULT ''",
            "fetched_image": "ALTER TABLE opportunity_submissions ADD COLUMN fetched_image TEXT NOT NULL DEFAULT ''",
            "phone": "ALTER TABLE users ADD COLUMN phone TEXT NOT NULL DEFAULT ''",
            "admin_approved": "ALTER TABLE users ADD COLUMN admin_approved INTEGER NOT NULL DEFAULT 0",
            "banned": "ALTER TABLE users ADD COLUMN banned INTEGER NOT NULL DEFAULT 0",
            "ban_reason": "ALTER TABLE users ADD COLUMN ban_reason TEXT NOT NULL DEFAULT ''",
            "last_active": "ALTER TABLE users ADD COLUMN last_active TEXT NOT NULL DEFAULT ''",
            "message_status": "ALTER TABLE project_messages ADD COLUMN status TEXT NOT NULL DEFAULT 'legacy_review'",
            "review_version": "ALTER TABLE projects ADD COLUMN review_version INTEGER NOT NULL DEFAULT 0",
        }.items():
            try:
                conn.execute(ddl)
            except sqlite3.OperationalError:
                pass

        conn.executescript("""
        CREATE TABLE IF NOT EXISTS message_incidents(
            id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
            project_id INTEGER REFERENCES projects(id) ON DELETE SET NULL, raw_text TEXT NOT NULL,
            reason TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'open', created_at TEXT NOT NULL,
            reviewed_at TEXT NOT NULL DEFAULT '');
        CREATE TABLE IF NOT EXISTS disbursements(
            id INTEGER PRIMARY KEY AUTOINCREMENT, project_id INTEGER NOT NULL REFERENCES projects(id),
            amount REAL NOT NULL, reference TEXT NOT NULL, note TEXT NOT NULL DEFAULT '',
            recorded_by INTEGER REFERENCES users(id), created_at TEXT NOT NULL);
        """)
        for item in OPPORTUNITY_SEEDS:
            conn.execute("""INSERT OR IGNORE INTO opportunities(type,title,provider,country,level,deadline,url,summary,tags,source,created_at) VALUES(:type,:title,:provider,:country,:level,:deadline,:url,:summary,:tags,:source,:created_at)""", {**item, "created_at": now_iso()})
        for prog in FEATURED_PROGRAMS:
            cur = conn.execute("""INSERT OR IGNORE INTO opportunities(type,title,provider,country,level,deadline,url,summary,tags,source,created_at)
                VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
                (prog["type"], prog["title"], prog["provider"], prog["country"], prog["level"],
                 prog["deadline"], prog["url"], prog["summary"], prog["tags"], "featured_program", now_iso()))
            if cur.rowcount:
                conn.execute("UPDATE opportunities SET auto_description=? WHERE id=?",
                    (make_auto_description({"type":prog["type"],"title":prog["title"],"provider":prog["provider"],
                      "country":prog["country"],"level":prog["level"],"deadline":prog["deadline"],"summary":prog["summary"]}), cur.lastrowid))
        for prog in FEATURED_PROGRAMS:
            # Do not overwrite an owner's checked deadline at the next deploy.
            conn.execute("UPDATE opportunities SET deadline=? WHERE source='featured_program' AND title=? "
                         "AND NOT EXISTS (SELECT 1 FROM opportunity_checks c WHERE c.opportunity_id=opportunities.id)",
                         (prog['deadline'], prog['title']))
            if prog['title'].startswith('Research Science Institute'):
                conn.execute("UPDATE opportunities SET summary=? WHERE source='featured_program' AND title=? "
                             "AND NOT EXISTS (SELECT 1 FROM opportunity_checks c WHERE c.opportunity_id=opportunities.id)",
                             (prog['summary'],prog['title']))
            updated=conn.execute("SELECT * FROM opportunities WHERE source='featured_program' AND title=?",(prog['title'],)).fetchone()
            if updated:
                conn.execute('UPDATE opportunities SET auto_description=? WHERE id=?',(make_auto_description(updated),updated['id']))
        # Old demo projects are retained for review, but no new shared-password account is created.
        # A one-time migration disables any existing well-known demo login.
        admin_email = OWNER_ADMIN_EMAIL
        configured_password = os.environ.get("ADMIN_PASSWORD", "")
        if len(configured_password) < 8 or configured_password == 'Admin123!':
            configured_password = ''
        existing_admin = conn.execute("SELECT id,salt,password_hash FROM users WHERE email=?", (admin_email,)).fetchone()
        bootstrap_locked = conn.execute("SELECT 1 FROM settings WHERE key='admin_bootstrap_locked'").fetchone()
        if not existing_admin:
            salt, hashed = hash_password(configured_password or secrets.token_urlsafe(32))
            conn.execute("INSERT INTO users(name,email,password_hash,salt,role,email_verified,admin_approved,created_at) VALUES(?,?,?,?,?,?,?,?)", ("70Scholar Owner Admin",admin_email,hashed,salt,"admin",0,1,now_iso()))
            if not configured_password:
                conn.execute("INSERT INTO settings(key,value) VALUES('admin_bootstrap_locked','1') ON CONFLICT(key) DO UPDATE SET value=excluded.value")
                print('WARNING: set a unique ADMIN_PASSWORD of at least 8 characters and restart to unlock the new owner account.',file=sys.stderr)
        else:
            vulnerable_default=verify_password('Admin123!',existing_admin['salt'],existing_admin['password_hash'])
            if vulnerable_default or bootstrap_locked:
                salt, hashed=hash_password(configured_password or secrets.token_urlsafe(32))
                conn.execute('UPDATE users SET salt=?,password_hash=? WHERE id=?',(salt,hashed,existing_admin['id']))
                conn.execute('DELETE FROM sessions WHERE user_id=?',(existing_admin['id'],))
                if configured_password:
                    conn.execute("DELETE FROM settings WHERE key='admin_bootstrap_locked'")
                else:
                    conn.execute("INSERT INTO settings(key,value) VALUES('admin_bootstrap_locked','1') ON CONFLICT(key) DO UPDATE SET value=excluded.value")
                    print('WARNING: the insecure default admin password was disabled. Set a unique ADMIN_PASSWORD and restart.',file=sys.stderr)
            conn.execute("UPDATE users SET role='admin',admin_approved=1,banned=0,ban_reason='' WHERE email=?",(admin_email,))
        # Only the configured owner email may remain admin. Others are downgraded.
        conn.execute("UPDATE users SET role='maker' WHERE role='admin' AND lower(email)<>lower(?)", (admin_email,))
        # Defense in depth: no account outside the allowlist can keep admin role.
        conn.execute("UPDATE users SET role='maker' WHERE role='admin' AND lower(email) NOT IN (%s)" % ",".join("?"*len(ADMIN_EMAIL_ALLOWLIST)), ADMIN_EMAIL_ALLOWLIST)
        # Do this once: v17 marked accounts verified without proof and allowed projects
        # and simulated payments to appear public. Preserve data but require fresh review.
        migrated = conn.execute("SELECT 1 FROM settings WHERE key='v18_privacy_migration'").fetchone()
        if not migrated:
            conn.execute("""UPDATE users SET email_verified=CASE WHEN EXISTS
                (SELECT 1 FROM email_tokens t WHERE t.user_id=users.id AND t.purpose='verify_email' AND t.used_at<>'')
                THEN 1 ELSE 0 END, admin_approved=0 WHERE lower(email)<>lower(?)""", (admin_email,))
            conn.execute("UPDATE users SET admin_approved=1, banned=0 WHERE lower(email)=lower(?)", (admin_email,))
            demo = conn.execute("SELECT id FROM users WHERE email='demo@70scholar.local'").fetchone()
            if demo:
                dsalt, dhash = hash_password(secrets.token_urlsafe(40))
                conn.execute("UPDATE users SET salt=?, password_hash=?, banned=1, ban_reason='Inactive legacy demo account' WHERE id=?", (dsalt, dhash, demo['id']))
            conn.execute("UPDATE projects SET status='pending_review', updated_at=? WHERE status='public'", (now_iso(),))
            conn.execute("UPDATE pledges SET status='legacy_unverified' WHERE status LIKE 'paid%'")
            conn.execute("UPDATE payments SET status='legacy_unverified' WHERE status LIKE 'paid%'")
            conn.execute("DELETE FROM sessions WHERE user_id IN (SELECT id FROM users WHERE banned=1 OR (email_verified=0 AND admin_approved=0))")
            conn.execute("INSERT INTO settings(key,value) VALUES('v18_privacy_migration',?)", (now_iso(),))
        # Seed the existing bundled pictures exactly once. An empty slideshow is a valid
        # owner choice, so never repopulate it merely because the table is empty.
        if not conn.execute("SELECT 1 FROM settings WHERE key='v19_slideshow_seeded'").fetchone():
            for position, (filename, caption) in enumerate(SLIDESHOW_PHOTOS):
                conn.execute("INSERT INTO slideshow_photos(bundled_path,caption,position,created_at) VALUES(?,?,?,?)",
                             (filename, caption, position, now_iso()))
            conn.execute("INSERT INTO settings(key,value) VALUES('v19_slideshow_seeded',?)", (now_iso(),))
        conn.execute("INSERT OR IGNORE INTO settings(key,value) VALUES('auto_sync','0')")
        conn.execute("INSERT OR IGNORE INTO settings(key,value) VALUES('platform_fund','0')")
        # Only fixed, non-secret categories are recorded for owner diagnostics.
        # Credentials, addresses, tokens and URL values must never be stored here.
        conn.execute("INSERT INTO settings(key,value) VALUES('system_email_setup_diagnostics_v1',?) "
                     "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                     (json.dumps(email_setup_diagnostics(), sort_keys=True),))
        for src in RSS_SOURCES:
            conn.execute("INSERT OR IGNORE INTO feed_sources(url,added_at) VALUES(?,?)", (src, now_iso()))
        # Backfill auto-generated descriptions for seeded opportunities.
        for row in conn.execute("SELECT id,type,title,provider,country,level,deadline,summary,auto_description FROM opportunities WHERE auto_description=''").fetchall():
            conn.execute("UPDATE opportunities SET auto_description=? WHERE id=?", (make_auto_description(row), row["id"]))
    if DATABASE_URL:
        # Supabase may install broad role defaults. Revoke again after creating tables.
        pg_compat.ensure_private_schema(DATABASE_URL, PG_SCHEMA)

def get_setting(key: str, default: str = "") -> str:
    with db() as conn:
        row = conn.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
    return row["value"] if row else default

def set_setting(key: str, value: str) -> None:
    with db() as conn:
        conn.execute("INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, value))

def _resolve_public(url: str):
    """Resolve once, reject every non-public address, then pin the connection to one of them."""
    parsed = urlparse(url)
    if (parsed.scheme not in ('http', 'https') or not parsed.hostname or parsed.username
            or parsed.password or any(ord(c) < 32 for c in url)):
        raise ValueError('Only ordinary public http/https links are allowed.')
    host = parsed.hostname.lower()
    if host in ('localhost', 'localhost.localdomain') or host.endswith(('.local', '.localhost')):
        raise ValueError('Private addresses are not allowed.')
    port = parsed.port or (443 if parsed.scheme == 'https' else 80)
    if port != (443 if parsed.scheme == 'https' else 80):
        raise ValueError('Only standard web ports are allowed.')
    results = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    addresses = []
    for info in results:
        ip = ipaddress.ip_address(info[4][0].split('%')[0])
        if not ip.is_global or ip.is_loopback or ip.is_private or ip.is_link_local or ip.is_reserved:
            raise ValueError('A private or reserved address was blocked.')
        if str(ip) not in addresses:
            addresses.append(str(ip))
    if not addresses:
        raise ValueError('No public address found.')
    return parsed, addresses

def is_safe_public_url(url: str) -> bool:
    try:
        _resolve_public(url)
        return True
    except Exception:
        return False

class _PinnedHTTPSConnection(http.client.HTTPSConnection):
    """TLS checks the original hostname, but the TCP socket connects to a verified IP."""
    def __init__(self, host, ip, port, timeout):
        super().__init__(host, port=port, timeout=timeout, context=ssl.create_default_context())
        self.pinned_ip = ip
    def connect(self):
        sock = socket.create_connection((self.pinned_ip, self.port), self.timeout)
        try:
            self.sock = self._context.wrap_socket(sock, server_hostname=self.host)
        except Exception:
            sock.close()
            raise

def safe_http_get_bytes(url: str, timeout: int = 10, max_bytes: int = 1_500_000) -> tuple[bytes, str]:
    # No proxy or second DNS resolution: every redirect is independently resolved,
    # checked and pinned. A surrounding firewall is still recommended in production.
    current = url
    for _ in range(6):
        parsed, addresses = _resolve_public(current)
        host = parsed.hostname
        port = parsed.port or (443 if parsed.scheme == 'https' else 80)
        last_error = None
        for ip in addresses:
            conn = None
            try:
                conn = (_PinnedHTTPSConnection(host, ip, port, timeout) if parsed.scheme == 'https'
                        else http.client.HTTPConnection(ip, port=port, timeout=timeout))
                path = parsed.path or '/'
                if parsed.query: path += '?' + parsed.query
                host_header = f'[{host}]' if ':' in host else host
                conn.request('GET', path, headers={'Host': host_header,
                    'User-Agent':'70ScholarBot/1.0 (opportunity preview)',
                    'Accept-Encoding':'identity', 'Connection':'close'})
                resp = conn.getresponse()
                if resp.status in (301,302,303,307,308):
                    location = resp.getheader('Location')
                    if not location: raise ValueError('Redirect has no destination.')
                    current = urljoin(current, location)
                    break
                if resp.status < 200 or resp.status >= 300:
                    raise ValueError(f'Source returned HTTP {resp.status}.')
                ctype = (resp.getheader('Content-Type') or '').lower()
                raw = resp.read(max_bytes + 1)
                if len(raw) > max_bytes: raise ValueError('Source is too large to preview.')
                return raw, ctype
            except (OSError, http.client.HTTPException, ssl.SSLError) as ex:
                last_error = ex
            finally:
                if conn: conn.close()
        else:
            raise ValueError('Could not connect to the source.') from last_error
    raise ValueError('Too many redirects.')

def safe_http_get(url: str, timeout: int = 10, max_bytes: int = 1_500_000) -> tuple[str, str]:
    raw, ctype = safe_http_get_bytes(url, timeout, max_bytes)
    return raw.decode('utf-8', errors='replace'), ctype

# Message safety checks are intentionally conservative. They cannot detect every
# obfuscation and can flag harmless wording; the owner can review and unban.
EMAIL_PATTERN = re.compile(r"(?i)\b[A-Z0-9._%+\-]+\s*(?:@|\[at\]|\(at\))\s*[A-Z0-9.\-]+\.[A-Z]{2,}\b")
URL_PATTERN = re.compile(r"(?i)\b(?:https?://|www\.)[^\s<>]+|\b[a-z0-9-]+(?:\.[a-z0-9-]+)*\.(?:com|org|net|rw|edu|io|me|co|gov|app)(?:/[^\s<>]*)?\b")
HANDLE_PATTERN = re.compile(r"(?<![\w@])@[A-Za-z0-9_.-]{2,}")
PHONE_PATTERN = re.compile(r"(?<!\w)\+?\d[\d\s().-]{5,}\d(?!\w)")
CONTACT_WORDS = re.compile(r"(?i)\b(?:whats\s*app|telegram|instagram|facebook|snapchat|tiktok|mobile\s*money|m[ -]?pesa|bank\s+account|my\s+address|home\s+address|national\s+id|phone\s+number|my\s+number|call\s+me|text\s+me|email\s+me|contact\s+me|dm\s+me|pay\s+me|send\s+me\s+money|my\s+name\s+is)\b")
HARASSMENT = re.compile(r"(?i)\b(?:kill yourself|i will kill you|you are worthless)\b")

def _registered_names(conn):
    return [r['name'].strip() for r in conn.execute('SELECT name FROM users')
            if len(r['name'].strip()) >= 4 and len(r['name'].strip().split()) >= 2]

def _name_pattern(names):
    names = sorted({x.strip() for x in names if x and len(x.strip()) >= 4 and len(x.strip().split()) >= 2}, key=len, reverse=True)
    return re.compile(r'(?<!\w)(?:' + '|'.join(re.escape(x) for x in names) + r')(?!\w)', re.I) if names else None

def _phone_match(text):
    return next((m for m in PHONE_PATTERN.finditer(text) if len(re.sub(r'\D', '', m.group())) >= 7), None)

def message_violation(text: str, names=(), blocked_phrases=()) -> str:
    if (EMAIL_PATTERN.search(text) or URL_PATTERN.search(text) or HANDLE_PATTERN.search(text)
            or _phone_match(text) or CONTACT_WORDS.search(text)):
        return 'Personal/contact information or off-platform payment/contact'
    name_re = _name_pattern(names)
    if name_re and name_re.search(text): return 'Personal name in message'
    if HARASSMENT.search(text): return 'Harassment or threats'
    folded = text.casefold()
    if any(p.strip() and p.strip().casefold() in folded for p in blocked_phrases):
        return 'Owner-configured blocked phrase'
    return ''

def redact_public_text(text: str, names=()) -> str:
    text = str(text or '')
    for pattern in (EMAIL_PATTERN, URL_PATTERN, HANDLE_PATTERN, CONTACT_WORDS):
        text = pattern.sub('[removed]', text)
    text = PHONE_PATTERN.sub(lambda m: '[removed]' if len(re.sub(r'\D','',m.group())) >= 7 else m.group(), text)
    name_re = _name_pattern(names)
    if name_re: text = name_re.sub('[name removed]', text)
    return text

def external_http_link(value: str) -> str:
    """Allow safe web URLs in href attributes without doing a network lookup."""
    value = (value or '').strip()
    try:
        p=urlparse(value); host=(p.hostname or '').lower()
        if (p.scheme not in ('http','https') or not host or p.username or p.password or
            len(value)>2000 or '\\' in value or any(ord(c)<32 or c.isspace() for c in value) or
            host in ('localhost','localhost.localdomain') or host.endswith(('.local','.localhost'))):
            return ''
        try:
            if not ipaddress.ip_address(host).is_global: return ''
        except ValueError:
            if host.startswith('0x') or re.fullmatch(r'[0-9.]+',host): return ''
        return value
    except (ValueError,TypeError):
        return ''

def anchor_url(value: str) -> str:
    return external_http_link(value) or '#'

def owner_payment_url() -> str:
    url = get_setting('owner_payment_link', '').strip()
    try:
        parsed = urlparse(url)
        if (parsed.scheme == 'https' and parsed.hostname and not parsed.username and not parsed.password
                and len(url) <= 1000 and not any(ord(c) < 32 or c.isspace() for c in url)):
            return url
    except Exception:
        pass
    return ''

def parse_amount(raw, minimum=Decimal('0.01'), maximum=Decimal('10000000')):
    try:
        val = Decimal(str(raw))
        if not val.is_finite() or val < minimum or val > maximum or val != val.quantize(Decimal('0.01')):
            return None
        return float(val)
    except (InvalidOperation, ValueError, TypeError):
        return None

def fetch_page_metadata(url: str) -> dict:
    """Extract title, description, image and site name from a public web page."""
    text, ctype = safe_http_get(url)
    if "html" not in ctype and "<" not in text[:500]:
        raise ValueError("That link does not look like a web page.")
    def meta(pattern):
        m = re.search(pattern, text, re.I | re.S)
        return strip_tags(m.group(1)).strip() if m else ""
    title = meta(r'<meta[^>]+property=["\']og:title["\'][^>]+content=["\']([^"\']+)') \
        or meta(r'<meta[^>]+name=["\']twitter:title["\'][^>]+content=["\']([^"\']+)') \
        or meta(r"<title[^>]*>(.*?)</title>")
    desc = meta(r'<meta[^>]+property=["\']og:description["\'][^>]+content=["\']([^"\']+)') \
        or meta(r'<meta[^>]+name=["\']description["\'][^>]+content=["\']([^"\']+)')
    img = meta(r'<meta[^>]+property=["\']og:image["\'][^>]+content=["\']([^"\']+)')
    site = meta(r'<meta[^>]+property=["\']og:site_name["\'][^>]+content=["\']([^"\']+)') \
        or urlparse(url).netloc.replace("www.", "")
    heading = meta(r"<h1[^>]*>(.*?)</h1>")
    body_text = strip_tags(re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", text, flags=re.I | re.S))[:1200]
    if not title:
        title = heading or urlparse(url).netloc
    if not desc:
        desc = body_text[:400] or "No description was found on this page. Verify the details before publishing."
    return {"title": title[:200], "summary": desc[:900], "image": img[:500],
            "site": site[:160], "url": url[:500], "type": infer_type(title),
            "deadline": infer_deadline(title + " " + desc + " " + body_text[:600])}

def make_auto_description(row) -> str:
    """Build a rich hover description from whatever fields exist."""
    typ = (row["type"] if "type" in row.keys() else "Opportunity") or "Opportunity"
    title = row["title"] or "Opportunity"
    provider = (row["provider"] if "provider" in row.keys() else "") or "Provider to verify"
    country = (row["country"] if "country" in row.keys() else "") or "Global / verify"
    level = (row["level"] if "level" in row.keys() else "") or "Students"
    deadline = (row["deadline"] if "deadline" in row.keys() else "") or "See official page"
    summary = (row["summary"] if "summary" in row.keys() else "") or ""
    bits = [f"{title} — a {typ.lower()} opportunity from {provider}.",
            f"Eligible level: {level}. Location: {country}. Deadline: {deadline}."]
    if summary: bits.append(summary.strip())
    bits.append("Always confirm dates and eligibility on the official page before applying.")
    return " ".join(bits)

def fetch_feed_items(url: str, timeout: int = 10) -> list[dict]:
    """Fetch RSS/Atom or a plain HTML page and return candidate opportunities."""
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https"):
        raise ValueError("Only http and https links are supported.")
    text, ctype = safe_http_get(url, timeout=timeout, max_bytes=2_000_000)
    items = []
    if "xml" in ctype or text.lstrip().startswith("<?xml") or "<rss" in text[:600] or "<feed" in text[:600]:
        try:
            root = ET.fromstring(text)
        except ET.ParseError:
            root = None
        if root is not None:
            nodes = root.findall(".//item") + root.findall(".//{http://www.w3.org/2005/Atom}entry")
            for n in nodes[:40]:
                def txt(*names):
                    for name in names:
                        v = n.findtext(name)
                        if v: return v.strip()
                    return ""
                title = strip_tags(txt("title", "{http://www.w3.org/2005/Atom}title"))
                link = txt("link")
                if not link:
                    le = n.find("{http://www.w3.org/2005/Atom}link")
                    link = le.get("href", "") if le is not None else ""
                desc = strip_tags(txt("description", "summary", "{http://www.w3.org/2005/Atom}summary"))
                if title:
                    items.append({"title": title[:200], "url": (link or url)[:500], "summary": desc[:600]})
    if not items:
        # Basic HTML link extraction for pages that are not feeds.
        for m in re.finditer(r'<a\b[^>]*href=["\']([^"\']+)["\'][^>]*>(.*?)</a>', text, re.I | re.S):
            href, label = m.group(1), strip_tags(m.group(2))
            if len(label) < 12 or href.startswith(("#", "javascript:", "mailto:")):
                continue
            if href.startswith("/"):
                href = f"{parsed.scheme}://{parsed.netloc}{href}"
            elif not href.startswith("http"):
                continue
            if re.search(r"scholar|grant|intern|compet|fellow|award|program|applic|bursar|fund", label, re.I):
                items.append({"title": label[:200], "url": href[:500], "summary": f"Found on {parsed.netloc}. Verify details on the source page."})
            if len(items) >= 30: break
    return items

def import_feed_items(items: list[dict], source: str) -> int:
    added = 0
    with db() as conn:
        for it in items:
            title = (it.get("title") or "").strip()
            link = (it.get("url") or source).strip()
            if not title or len(title) < 8: continue
            desc = (it.get("summary") or "").strip() or "Auto-imported listing. Verify eligibility and deadline on the source page."
            typ = infer_type(title)
            deadline = infer_deadline(title + " " + desc)
            provider = urlparse(link).netloc.replace("www.", "") or "Community source"
            desc_full = desc + f" Source: {provider}."
            cur = conn.execute("INSERT OR IGNORE INTO opportunities(type,title,provider,country,level,deadline,url,summary,tags,source,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                               (typ, title, provider, "Global / verify", "Students, youth, builders", deadline, link, desc[:600], "auto", source, now_iso()))
            if cur.rowcount:
                added += 1
                conn.execute("UPDATE opportunities SET auto_description=? WHERE id=?", (make_auto_description({"type":typ,"title":title,"provider":provider,"country":"Global / verify","level":"Students, youth, builders","deadline":deadline,"summary":desc}), cur.lastrowid))
        conn.execute("INSERT INTO sync_logs(source,imported,message,created_at) VALUES(?,?,?,?)", (source, added, "OK", now_iso()))
    return added

def run_auto_sync() -> tuple[int, list[str]]:
    """Import from all enabled saved links. Called by the toggle and background worker."""
    total = 0; notes = []
    with db() as conn:
        sources = [r["url"] for r in conn.execute("SELECT url FROM feed_sources WHERE enabled=1").fetchall()]
    for src in sources:
        try:
            n = import_feed_items(fetch_feed_items(src), src)
            total += n; notes.append(f"{n} from {src}")
        except Exception as ex:
            notes.append(f"failed {src}: {str(ex)[:80]}")
    return total, notes

def auto_sync_worker() -> None:
    """Background loop: while auto_sync is ON, refresh saved links periodically."""
    while True:
        time.sleep(60)
        try:
            if get_setting("auto_sync", "0") != "1": continue
            last = float(get_setting("auto_sync_last", "0") or 0)
            if time.time() - last < AUTO_SYNC_INTERVAL_SECONDS: continue
            run_auto_sync()
            set_setting("auto_sync_last", str(time.time()))
        except Exception as ex:
            print("auto-sync error:", ex, file=sys.stderr)

def listed_deadline_date(value: str) -> date | None:
    """Read only unambiguous single dates; don't guess at seasons or multiple cycles.

    A date alone never proves a listing is open. The deliberately narrow textual
    form covers records such as '1 November 2026, 23:59 UTC (qualification)'.
    Everything else remains unconfirmed until the owner checks it.
    """
    text = ' '.join(str(value or '').strip().split())
    try:
        if re.fullmatch(r'\d{4}-\d{2}-\d{2}', text):
            return date.fromisoformat(text)
        m = re.fullmatch(r'(\d{1,2}) ([A-Za-z]+) (\d{4})(?:,?\s+\d{1,2}:\d{2}\s+(?:UTC|GMT))?(?:\s+\([A-Za-z -]{1,40}\))?', text, re.I)
        if m:
            months = {name.lower(): i for i, name in enumerate(
                ('January','February','March','April','May','June','July','August','September','October','November','December'), 1)}
            if m.group(2).lower() in months:
                return date(int(m.group(3)), months[m.group(2).lower()], int(m.group(1)))
    except (ValueError, OverflowError):
        pass
    return None


def deadline_mentions_closed(value: str) -> bool:
    """Report an explicit closed/past-cycle note, not an inferred live status."""
    text = str(value or '')
    if re.search(r'\b(?:not|never)\s+(?:yet\s+)?(?:closed|ended|passed)\b', text, re.I):
        return False
    return bool(re.search(r'\b(?:closed|ended|passed)\b', text, re.I))


def deadline_badge(deadline: str, today: date | None = None) -> str:
    listed = listed_deadline_date(deadline)
    if not listed:
        return 'Closed or past cycle noted — verify' if deadline_mentions_closed(deadline) else 'Date unconfirmed — verify'
    days = (listed - (today or datetime.now(timezone.utc).date())).days
    if days < 0: return 'Past listed date — verify'
    if days == 0: return 'Listed date is today — verify time'
    if days <= 30: return f'Listed date in {days} days — verify'
    return f'Listed date: {listed.strftime("%d %b %Y")} — verify'


def _row_value(item, key, default=None):
    try: return item[key]
    except (KeyError, IndexError, TypeError): return default


def current_listing_review(item):
    """Use a review only while its exact deadline and link still match."""
    checked = _row_value(item, 'review_checked_at', '') or ''
    status = _row_value(item, 'review_availability', '') or ''
    if (checked and status in ('open', 'closed', 'unknown') and
        _row_value(item, 'review_deadline_snapshot') == item['deadline'] and
        _row_value(item, 'review_url_snapshot') == item['url']):
        return checked, status
    return '', 'unknown'


def listing_review_note(item):
    checked, status = current_listing_review(item)
    if not checked:
        return 'No owner check recorded for this date and link. Verify the current cycle and details with the official organiser.'
    try:
        when = datetime.fromisoformat(checked).astimezone(timezone.utc).strftime('%d %b %Y, %H:%M UTC')
    except (ValueError, TypeError):
        return 'The recorded check date is unavailable. Verify the current details with the official organiser.'
    state = {'open': 'applications were marked open at that check',
             'closed': 'applications were marked closed at that check',
             'unknown': 'application status was unconfirmed at that check'}[status]
    return f'Last checked by the owner: {when}; {state}. Dates and status may change—verify with the organiser.'


def listing_badge(item, today: date | None = None):
    _, status = current_listing_review(item)
    if status == 'closed': return 'Marked closed at last check — verify'
    return deadline_badge(item['deadline'], today)


def deadline_matches(item, choice: str, today: date | None = None) -> bool:
    if choice not in ('upcoming', 'next30', 'past', 'unspecified'): return True
    listed = listed_deadline_date(item['deadline'])
    _, status = current_listing_review(item)
    days = (listed - (today or datetime.now(timezone.utc).date())).days if listed else None
    if choice == 'unspecified': return listed is None
    if choice == 'past': return status == 'closed' or deadline_mentions_closed(item['deadline']) or (days is not None and days < 0)
    if days is None or status == 'closed' or days < 0: return False
    return choice == 'upcoming' or days <= 30

def flash(message: str, kind: str = "info") -> str:
    return f"<div class='flash {e(kind)}'>{e(message)}</div>" if message else ""

def brand_logo() -> str:
    return f"""<img class="logo-img" src="/static/images/seven-scholars-mark.jpg?v={APP_VERSION}" alt="" width="68" height="68"><span class='logo-text'><span class='logo-first'>70</span><span class='logo-last'>Scholar</span></span>"""


def page_shell(title: str, body: str, user: sqlite3.Row | None = None, active: str = "", *,
               description: str = '', public_path: str = '') -> str:
    logo = brand_logo()
    full_title = f'{title} — {APP_NAME}'
    description = description or f'{APP_NAME} helps students discover opportunities, showcase projects, connect with sponsors, and build what comes next.'
    # Only public editorial pages get canonical and social metadata. The root is
    # validated configuration, never a request Host or a user's personal URL.
    base = search_site_base_url()
    social_meta = ''
    if base and public_path in ('/', *growth_content.PUBLIC_CONTENT_PATHS):
        canonical = base + public_path
        preview = base + '/static/images/social-preview.jpg'
        social_meta = (f'<link rel="canonical" href="{e(canonical)}">'
                       f'<meta property="og:type" content="website">'
                       f'<meta property="og:site_name" content="{e(APP_NAME)}">'
                       f'<meta property="og:title" content="{e(full_title)}">'
                       f'<meta property="og:description" content="{e(description)}">'
                       f'<meta property="og:url" content="{e(canonical)}">'
                       f'<meta property="og:image" content="{e(preview)}">'
                       f'<meta property="og:image:width" content="1200">'
                       f'<meta property="og:image:height" content="630">'
                       f'<meta property="og:image:alt" content="70Scholar emblem with a group at a school award event">'
                       f'<meta name="twitter:card" content="summary_large_image">'
                       f'<meta name="twitter:title" content="{e(full_title)}">'
                       f'<meta name="twitter:description" content="{e(description)}">'
                       f'<meta name="twitter:image" content="{e(preview)}">')
    phone_link = re.sub(r'[^0-9+]', '', HELPLINE_PHONE)
    compose_url = 'https://mail.google.com/mail/?' + urlencode({'view': 'cm', 'fs': '1', 'to': HELPLINE_EMAIL})
    email_app_url = 'mailto:' + quote(HELPLINE_EMAIL, safe='@.+-_')
    if user:
        if "profile_photo_url" in user.keys() and user["profile_photo_url"]:
            avatar = f"<img src='{e(user['profile_photo_url'])}' alt='Profile photo'>"
        else:
            avatar = f"<img src='/static/images/default-avatar.svg?v={APP_VERSION}' alt='Profile picture'>"
        profile_link = f"<a class='nav-profile {'is-active' if active=='account' else ''}' href='/account' aria-label='Account settings'>{avatar}</a><span class='nav-username'>{e(user['name'].split()[0])}</span>"
        admin_link = (f"<a class='nav-link {'is-active' if active=='admin' else ''}' href='/admin'>Admin</a>"
                      f"<a class='nav-link {'is-active' if active=='users' else ''}' href='/admin/users'>Users</a>") if is_admin(user) else ''
        nav_auth = f"""<a class="nav-link {'is-active' if active=='dashboard' else ''}" href="/dashboard">Dashboard</a><a class="nav-link {'is-active' if active=='workspace' else ''}" href="/workspace">Workspace</a><a class="nav-link {'is-active' if active=='messages' else ''}" href="/messages">Messages</a><a class="nav-link {'is-active' if active=='submit' else ''}" href="/submit">Add opportunity</a><a class="nav-link {'is-active' if active=='account' else ''}" href="/account">Account</a>{admin_link}{profile_link}<form class="logout-form" action="/logout" method="post"><input type="hidden" name="csrf" value="{e(user['csrf'])}"><button>Log out</button></form>"""
    else:
        nav_auth = "<a class='nav-link' href='/login'>Log in</a><a class='pill small' href='/signup'>Create account</a>"
    return f"""<!DOCTYPE html><html lang="en"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1.0"><title>{e(full_title)}</title><meta name="description" content="{e(description)}">{social_meta}<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin><link href="https://fonts.googleapis.com/css2?family=Fraunces:ital,wght@0,300;0,500;0,600;1,400;1,500&family=Manrope:wght@400;500;600;700;800&display=swap" rel="stylesheet"><link rel="icon" type="image/png" sizes="192x192" href="/static/favicon.png?v={APP_VERSION}"><link rel="shortcut icon" href="/favicon.ico?v={APP_VERSION}"><link rel="stylesheet" href="/static/styles.css?v={APP_VERSION}"></head><body><header class="site-header"><a href="/" class="logo">{logo}</a><nav class="top-nav" aria-label="Primary navigation"><a class="nav-link {'is-active' if active=='opportunities' else ''}" href="/opportunities">Opportunities</a><a class="nav-link {'is-active' if active=='competitions' else ''}" href="/competitions">Competitions</a><a class="nav-link {'is-active' if active=='courses' else ''}" href="/courses">Courses</a><a class="nav-link {'is-active' if active=='exams' else ''}" href="/exams">Exams</a><a class="nav-link {'is-active' if active=='programs' else ''}" href="/programs">Programs</a><a class="nav-link {'is-active' if active=='guides' else ''}" href="/guides">Student guides</a><a class="nav-link {'is-active' if active=='marketplace' else ''}" href="/marketplace">Marketplace</a>{nav_auth}</nav><span class="mobile-nav-hint">Swipe the menu for more →</span></header><main>{body}</main><footer class="footer"><div class="logo">{logo}</div><p>{APP_TAGLINE}</p>
    <div class="helpline"><span class="helpline-label">Need help?</span>
      <div class="helpline-contacts">
        <a class="helpline-phone" href="tel:{e(phone_link)}"><svg class="contact-icon" aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M22 16.9v3a2 2 0 0 1-2.2 2 19.8 19.8 0 0 1-8.6-3.1 19.5 19.5 0 0 1-6-6A19.8 19.8 0 0 1 2.1 4.2 2 2 0 0 1 4.1 2h3a2 2 0 0 1 2 1.7l.3 1.8a2 2 0 0 1-.6 1.8L7.5 8.6a16 16 0 0 0 7.9 7.9l1.3-1.3a2 2 0 0 1 1.8-.6l1.8.3a2 2 0 0 1 1.7 2z"/></svg> {e(HELPLINE_PHONE)}</a>
        <div class="helpline-email-row"><a class="helpline-email" href="{e(compose_url)}" target="_blank" rel="noopener noreferrer" aria-label="Write an email to {e(HELPLINE_EMAIL)} in Gmail"><svg class="contact-icon" aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="5" width="18" height="14" rx="2"/><path d="m3 7 9 6 9-6"/></svg> {e(HELPLINE_EMAIL)}</a><a class="helpline-email-app" href="{e(email_app_url)}">Use email app</a></div>
      </div></div>
    <p class="footer-links"><a href="/guides">Student guides</a> <span aria-hidden="true">·</span> <a href="/trust">Privacy &amp; trust</a></p>
    <p class="copyright">© {datetime.now(timezone.utc).year} {COMPANY_NAME}. All rights reserved.</p></footer><script src="/static/app.js?v={APP_VERSION}"></script></body></html>"""


def daily_verse(at: datetime | None = None):
    """Return the same passage to everyone for each calendar day in Rwanda.

    The ordinal, rather than day-of-month, advances across month/year boundaries
    and leap days. An explicit datetime must have a timezone for reliable tests.
    """
    instant = at or datetime.now(timezone.utc)
    if instant.tzinfo is None or instant.utcoffset() is None:
        raise ValueError('A timezone-aware datetime is required')
    day = instant.astimezone(RWANDA_TIME).date()
    return DAILY_VERSES[day.toordinal() % len(DAILY_VERSES)], day


def render_daily_verse(at: datetime | None = None) -> str:
    verse, day = daily_verse(at)
    date_label = f"{day.strftime('%B')} {day.day}, {day.year}"
    return f'''<section class="verse-section" aria-labelledby="daily-verse-title">
      <div class="verse-inner">
        <div class="verse-intro"><p class="eyebrow eyebrow-dark">A moment of inspiration</p>
          <h2 id="daily-verse-title">Verse of the day.</h2>
          <p class="verse-date"><time datetime="{day.isoformat()}">{e(date_label)}</time> · Rwanda time</p>
        </div>
        <figure class="verse-card">
          <span class="verse-mark" aria-hidden="true">“</span>
          <blockquote><p>{e(verse['text'])}</p></blockquote>
          <figcaption><a href="{e(verse['source'])}" target="_blank" rel="noopener noreferrer" aria-label="Read {e(verse['reference'])} in the World English Bible">{e(verse['reference'])} <span aria-hidden="true">↗</span></a>
            <span class="verse-translation">World English Bible</span></figcaption>
        </figure>
      </div>
    </section>'''


def render_public_stories(conn=None) -> str:
    """Display only owner-attested stories, without account names or contact details."""
    if conn is None:
        with db() as local_conn:
            return render_public_stories(local_conn)
    rows = conn.execute("SELECT story,created_at FROM success_stories WHERE consent_attested=1 AND verified_attested=1 ORDER BY created_at DESC,id DESC LIMIT 20").fetchall()
    names = _registered_names(conn) if rows else []
    if not rows:
        return '<p class="empty">No student stories have been shared yet.</p>'
    cards = ''.join(f'<blockquote class="success-story"><p>{e(redact_public_text(row["story"], names)).replace(chr(10), "<br>")}</p><footer>70Scholar community member</footer></blockquote>' for row in rows)
    return f'<div class="success-stories">{cards}</div>'


def render_home(user):
    # Reuse one connection for all homepage data. Three separate connections to
    # the remote database made visitors wait before the browser received HTML.
    with db() as conn:
        stats = conn.execute("""SELECT
            (SELECT COUNT(*) FROM opportunities) AS opportunities,
            (SELECT COUNT(*) FROM projects WHERE status='public') AS projects,
            (SELECT COALESCE(SUM(amount),0) FROM pledges WHERE status='paid_confirmed') AS pledged""").fetchone()
        stories = render_public_stories(conn)
        slideshow = render_slideshow(conn)
    story_section = f'''<section class="story-section"><div class="story-inner"><p class="eyebrow eyebrow-dark">The story 70Scholar is building</p><h2>A path for the student who almost gave up searching.</h2><p>70Scholar was created for students who keep asking, "Where are the scholarships, internships, competitions, sponsors, and people who will believe in my project?" The goal is to make answers easier to find, applications easier to prepare, and student projects easier to support.</p><p>We share student experiences only when the owner has checked them and has permission to publish them. We do not guarantee an award or funding.</p><div class="impact-stats"><div><strong>{stats['opportunities']}</strong><span>opportunities and competitions listed</span></div><div><strong>{stats['projects']}</strong><span>student projects published</span></div><div><strong>{money(stats['pledged'])}</strong><span>owner-confirmed support</span></div></div></div></section>'''
    success_section = f'''<section class="success-section"><div class="resources-inner"><p class="eyebrow eyebrow-dark">Shared with permission</p><h2>Student stories.</h2><p>We share experiences only when the owner has checked them and has permission.</p>{stories}<a class="resource-all" href="/trust#student-stories">Privacy, review and trust <span aria-hidden="true">→</span></a></div></section>'''
    hero_section = f'''<section class="hero" id="hero"><img class="hero-background" src="/static/images/hero-school-group.jpg?v={APP_VERSION}" alt="Students and educators together at a school award event" width="1600" height="1066" fetchpriority="high"><div class="hero-content"><img class="hero-logo" src="/static/images/seven-scholars-mark.jpg?v={APP_VERSION}" alt="Seven Scholars logo" width="720" height="720"><p class="eyebrow">Discover. Prepare. Build.</p><h1>There's a version of your future<br>still waiting to be found.</h1><p class="subhead">Explore scholarships, internships, grants and competitions — and use your private workspace to develop projects and seek support.</p><div class="hero-actions"><a href="/opportunities" class="cta-primary">Explore opportunities <span class="arrow">→</span></a><a href="/marketplace" class="cta-secondary">Explore student projects</a></div><p class="hero-micro">Always confirm current dates and eligibility with the official organiser.</p></div><div class="scroll-hint" aria-hidden="true"><span></span></div></section>'''
    gap_section = '''<section class="gap-section"><p class="eyebrow eyebrow-dark">Why most students miss out</p><p class="gap-statement">A promising opportunity is easier to pursue when you find it early, understand the requirements and have time to prepare.</p></section>'''
    journey_section = '''<section class="journey-section" id="journey"><div class="journey-header"><p class="eyebrow">The path across</p><h2>Discover. Build. Launch. Fund.</h2></div><div class="journey-path"><div class="journey-step"><span class="step-number">01</span><h3>Discover</h3><p>Browse listings, save those that interest you, and check the organiser's current requirements.</p></div><div class="journey-step"><span class="step-number">02</span><h3>Build</h3><p>Keep drafts, pitch text, links, files, and project details in your private account so unfinished work stays safe.</p></div><div class="journey-step"><span class="step-number">03</span><h3>Launch</h3><p>Submit a project and its files for owner review; once approved, supporters can explore it in the marketplace.</p></div></div></section>'''
    opportunities_section = '''<section class="opportunities-section"><div class="opp-header"><p class="eyebrow eyebrow-dark">What's waiting on the other side</p><h2>Find opportunities to explore and check your fit.</h2></div><div class="opportunity-cards feature-cards"><div class="opp-card"><div class="icon-dot">🎓</div><h3>Scholarships</h3><p>Explore funding listings and filter by country, education level and listed dates.</p></div><div class="opp-card"><div class="icon-dot">💼</div><h3>Internships</h3><p>Explore internship listings and check the organiser's experience and eligibility requirements.</p></div><div class="opp-card"><div class="icon-dot">💡</div><h3>Grants</h3><p>Funding to help students and young innovators develop their ideas.</p></div><a class="opp-card opp-card-link" href="/competitions"><div class="icon-dot">🏆</div><h3>Competitions</h3><p>Explore international competitions, olympiads and other contests.</p></a></div></section>'''
    workspace_section = '''<section class="workspace-section"><div class="workspace-inner"><div class="workspace-visual" aria-hidden="true"><div class="ws-card c1"></div><div class="ws-card c2"></div><div class="ws-card c3"></div></div><div class="workspace-copy"><p class="eyebrow">Where the work actually happens</p><h2>Not just a plan. A place to build it.</h2><p>Create an account, save project drafts and upload files. Submit your work for owner review before it appears in the marketplace. When the owner has configured a payment link, supporters can request to contribute; funding is not guaranteed.</p></div></div></section>'''
    final_cta_section = '''<section class="final-cta" id="final-cta"><h2>Cross over.</h2><p>Somewhere on the other side, there's a deadline that hasn't found you yet. Better to be early.</p><a href="/signup" class="cta-primary">Create your free workspace <span class="arrow">→</span></a></section>'''
    programs_section = """<section class="programs-section"><div class="programs-inner">
      <p class="eyebrow">Explore programmes</p><h2>Find a programme for your next step.</h2>
      <p>Sign in to browse summer bootcamps and featured programmes, check their requirements and follow their official links.</p>
      <a class="cta-primary" href="/programs">Explore featured programs <span class="arrow">→</span></a>
      </div></section>"""
    body = (hero_section + render_daily_verse() + render_typewriter() + journey_section + opportunities_section
            + programs_section + gap_section + slideshow
            + workspace_section + story_section + growth_content.render_home_resources() + success_section
            + render_extra_features(stats["opportunities"]) + final_cta_section)
    return page_shell('Scholarships, Competitions & Student Projects', body, user,
                      description='Discover scholarships, international competitions and practical student guides with 70Scholar. Build projects and explore support after signing in.',
                      public_path='/')

SLIDESHOW_PHOTOS = [
    ("ilead-students.jpg", "Students standing together outside their school"),
    ("students-reading.jpg", "Students reading together"),
    ("university-graduation.jpg", "University graduates at a ceremony"),
    ("graduation-speech.jpg", "A graduate speaking at a ceremony"),
    ("ilead-classmates.jpg", "Classmates together on school grounds"),
    ("slide-01.jpg", "Students studying together in a school library"),
    ("slide-02.jpg", "A student working at the chalkboard"),
    ("slide-03.jpg", "Education leaders at a national event"),
    ("slide-04.jpg", "Students collaborating around a table"),
    ("slide-05.jpg", "School leaders and partners"),
    ("slide-06.jpg", "A classroom of students in uniform"),
    # slide-07 was removed by the owner from the live slideshow. The 2026-11-02
    # public snapshot confirms this selection; recheck before a fresh cutover.
    ("slide-08.jpg", "Education stakeholders at a national dialogue"),
    ("slide-09.jpg", "Delegates at an education conference"),
    ("slide-10.jpg", "A ministerial address on education policy"),
    ("slide-11.jpg", "Examination materials presented to a student"),
    ("slide-12.jpg", "Students sitting national examinations"),
]

def hover_card(inner: str, description: str, extra_class: str = "") -> str:
    # Retain the structural wrapper, but no cursor-following description.
    return f'<div class="hover-card {extra_class}">{inner}</div>'


def slide_image_url(slide) -> str:
    if slide['bundled_path']:
        return f"/static/images/slides/{quote(slide['bundled_path'], safe='')}?v={APP_VERSION}"
    return f"/slide-image?id={slide['id']}"


def normalize_slide_photo(raw: bytes) -> bytes:
    """Decode a bounded still photo, correct its orientation and strip private metadata.

    Never trust a filename or a supplied MIME type. Stored uploads are re-encoded JPEGs;
    source JPEG, PNG and WebP are supported. This also avoids serving active content.
    """
    if not raw or len(raw) > MAX_SLIDE_UPLOAD_BYTES:
        raise ValueError('Choose a photo no larger than 8 MB.')
    try:
        with warnings.catch_warnings():
            warnings.simplefilter('error', Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(raw)) as probe:
                if probe.format not in ('JPEG', 'PNG', 'WEBP'):
                    raise ValueError('Choose a JPEG, PNG or WebP photo.')
                if probe.width < 1 or probe.height < 1 or probe.width * probe.height > MAX_SLIDE_PIXELS:
                    raise ValueError('The photo is too large in pixels; use at most 36 megapixels.')
                if getattr(probe, 'n_frames', 1) != 1:
                    raise ValueError('Please choose a still photo, not an animation.')
                probe.verify()
            with Image.open(io.BytesIO(raw)) as photo:
                photo.load()
                photo = ImageOps.exif_transpose(photo)
                photo.thumbnail((1920, 1920), Image.Resampling.LANCZOS)
                if photo.mode in ('RGBA', 'LA') or 'transparency' in photo.info:
                    rgba = photo.convert('RGBA')
                    clean = Image.new('RGB', rgba.size, 'white')
                    clean.paste(rgba, mask=rgba.getchannel('A'))
                else:
                    clean = photo.convert('RGB')
                output = io.BytesIO()
                clean.save(output, 'JPEG', quality=88, optimize=True, progressive=True)
                return output.getvalue()
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError('Choose a valid, non-animated JPEG, PNG or WebP photo.') from exc


def render_slideshow(conn=None) -> str:
    if conn is None:
        with db() as local_conn:
            return render_slideshow(local_conn)
    photos = conn.execute('SELECT id,bundled_path,caption,position FROM slideshow_photos ORDER BY position,id').fetchall()
    # When the owner removes every image, hide the empty section and its controls.
    if not photos:
        return ''
    slides = []
    for i, photo in enumerate(photos):
        caption = photo['caption'].strip()
        alt = caption or 'Slideshow photograph'
        figcaption = f'<figcaption>{e(caption)}</figcaption>' if caption else ''
        url = slide_image_url(photo)
        # Keep the first photo available without JavaScript; defer all other
        # photographs until they are needed instead of downloading the full
        # owner-controlled slideshow at once on a mobile connection.
        img_src = url if i == 0 else 'data:image/gif;base64,R0lGODlhAQABAAD/ACwAAAAAAQABAAACADs='
        deferred = '' if i == 0 else f' data-src="{e(url)}"'
        slides.append(f'<figure class="slide {"is-active" if i == 0 else ""}" data-index="{i}" aria-hidden="{"false" if i == 0 else "true"}">'
                      f'<img src="{e(img_src)}"{deferred} alt="{e(alt)}" loading="lazy" decoding="async">'
                      f'{figcaption}</figure>')
    dots = "".join(f'<button class="slide-dot {"is-active" if i == 0 else ""}" data-go="{i}" aria-label="Show photo {i+1}"></button>' for i in range(len(photos)))
    return f"""<section class="slideshow-section" id="gallery">
      <div class="slideshow-head"><p class="eyebrow eyebrow-dark">Learning, growing, achieving</p>
      <h2>Moments along the learning journey.</h2></div>
      <div class="slideshow" id="slideshow">
        <div class="slides">{''.join(slides)}</div>
        <button class="slide-nav prev" data-dir="-1" aria-label="Previous photo">‹</button>
        <button class="slide-nav next" data-dir="1" aria-label="Next photo">›</button>
        <div class="slide-dots">{dots}</div>
        <span class="slide-counter"><strong id="slideCurrent">1</strong> / {len(photos)}</span>
      </div>
    </section>"""

def render_typewriter() -> str:
    return """<section class="typewriter-band"><p class="typewriter-label">Everything you need, in one place</p>
      <p class="typewriter-line"><span id="typewriter"></span><span class="typewriter-caret" aria-hidden="true"></span></p>
      <p class="typewriter-sub">Opportunities, courses, exam prep, applications and funding — built for students who are ready to move.</p></section>"""

def render_extra_features(opportunity_count: int) -> str:
    """Extra homepage sections: feature grid, live stats, how-it-works, FAQ, CTA."""
    return f"""<section class="feature-section" id="features">
      <div class="feature-inner"><p class="eyebrow eyebrow-dark">Built for the whole journey</p>
      <h2>One account. Every step from discovery to funding.</h2>
      <div class="feature-grid">
        <a class="feature-tile" href="/opportunities"><span class="feature-icon">🔎</span><h3>Opportunity finder</h3><p>Search by country, level, field and deadline. Save what fits.</p></a>
        <a class="feature-tile" href="/competitions"><span class="feature-icon">🏆</span><h3>Competitions</h3><p>Explore international competitions, olympiads and hackathons.</p></a>
        <a class="feature-tile" href="/courses"><span class="feature-icon">📚</span><h3>Pre-university courses</h3><p>Explore course topics to help plan your preparation.</p></a>
        <a class="feature-tile" href="/exams"><span class="feature-icon">📝</span><h3>Official exam links</h3><p>Find the exam provider’s own information and registration pages.</p></a>
        <a class="feature-tile" href="/submit"><span class="feature-icon">➕</span><h3>Community submissions</h3><p>Add a scholarship or competition and help other students find it.</p></a>
        <a class="feature-tile" href="/marketplace"><span class="feature-icon">🚀</span><h3>Project marketplace</h3><p>Submit a project for review and seek support.</p></a>
        <a class="feature-tile" href="/signup"><span class="feature-icon">🔐</span><h3>Your private workspace</h3><p>Drafts, uploads, saved listings and messages in one place.</p></a>
      </div></div></section>
    <section class="trust-section"><div class="trust-inner">
      <div class="trust-stat"><strong data-count="{opportunity_count}">{opportunity_count}</strong><span>opportunities and competitions listed</span></div>
      <div class="trust-stat"><strong data-count="{len(FEATURED_PROGRAMS)}">{len(FEATURED_PROGRAMS)}</strong><span>featured programmes</span></div>
      <div class="trust-stat"><strong data-count="{len(PREUNI_COURSES)}">{len(PREUNI_COURSES)}</strong><span>pre-university courses</span></div>
      <div class="trust-stat"><strong data-count="{len(EXAM_PREP)}">{len(EXAM_PREP)}</strong><span>official exam links</span></div>
    </div></section>
    <section class="faq-section"><div class="faq-inner"><p class="eyebrow eyebrow-dark">Good to know</p><h2>Questions students ask us.</h2>
      <details class="faq-item"><summary>Do I need an account to see opportunities?</summary><p>Yes. Create a free account or log in to browse opportunities, courses, official exam links, the marketplace and your workspace. The homepage, student guides and trust information are open to everyone.</p></details>
      <details class="faq-item"><summary>Are courses and exams free?</summary><p>The course pages show topic outlines rather than full lessons. Exam links go to the official providers, who set their own fees and registration rules.</p></details>
      <details class="faq-item"><summary>Can I add an opportunity?</summary><p>Yes. Use “Add opportunity” after signing in. Your submission stays private until the admin approves it.</p></details>
      <details class="faq-item"><summary>How does project funding work?</summary><p>When the owner configures a payment link, supporters can use it to pay the owner. The owner reviews payment records and separately decides whether and how to support project creators. A link visit alone does not confirm a payment.</p></details>
      <details class="faq-item"><summary>Are projects reviewed?</summary><p>Yes. New projects and later changes are reviewed by the owner before they appear in the marketplace.</p></details>
    </div></section>
    <section class="cta-band"><h2>Your next opportunity is already out there.</h2><p>Join 70Scholar and start building the future you can see.</p><div class="hero-actions"><a class="cta-primary" href="/signup">Create your free account <span class="arrow">→</span></a><a class="cta-secondary dark" href="/login">Log in</a></div></section>"""

def render_courses(user, msg: str = ""):
    cards = "".join([
        hover_card(
            f"""<article class="course-card"><span class="tag">{e(c['category'])}</span><h3>{e(c['title'])}</h3>
            <p class="provider">{e(c['level'])} · {e(c['duration'])}</p><p>{e(c['summary'])}</p>
            <ul class="check-list">{''.join(f'<li>{e(t)}</li>' for t in c['topics'])}</ul>
            <form method="post" action="/course/enrol" class="inline-form">
            <input type="hidden" name="csrf" value="{e(user['csrf'])}">
            <input type="hidden" name="course_key" value="{e(c['title'])}">
            <input type="hidden" name="kind" value="course">
            <button class="cta-primary slim" type="submit">Join this course</button></form></article>""",
            f"{c['title']}: {c['summary']} Level: {c['level']}. Duration: {c['duration']}. Covers " + ", ".join(c['topics']) + ".",
            "course-wrap") for c in PREUNI_COURSES
    ])
    body = f"""<section class="page-hero compact"><p class="eyebrow">Pre-university academy</p>
      <h1>Get ready before you apply.</h1><p>Short, practical courses that close the gap between secondary school and university.</p></section>
      <section class="panel-section">{flash(msg,'success') if msg else ''}
      <div class="course-grid">{cards}</div></section>"""
    return page_shell("Pre-university courses", body, user, "courses")

def render_exams(user, msg: str = ""):
    cards = ''.join(
        f'''<article class="course-card exam-card"><span class="tag">{e(c['category'])}</span>
        <h3>{e(c['title'])}</h3><p class="provider">{e(c['provider'])}</p><p>{e(c['summary'])}</p>
        <a class="cta-primary slim" href="{e(c['url'])}" target="_blank" rel="noopener noreferrer">Visit official exam site ↗</a></article>'''
        for c in EXAM_PREP
    )
    body = f'''<section class="page-hero compact"><p class="eyebrow">Official exam links</p>
      <h1>Find the official exam site.</h1><p>Choose an exam to visit its provider directly. 70Scholar does not register you for these exams.</p></section>
      <section class="panel-section">{flash(msg,'info') if msg else ''}
      <p class="filter-hint">The provider sets dates, availability, requirements and fees. Check its current information before paying or applying. Some school exams are arranged through a coordinator.</p>
      <div class="course-grid">{cards}</div><p class="filter-hint">University- and scholarship-specific aptitude tests have no single official site. Check the relevant university or scholarship organiser directly.</p></section>'''
    return page_shell("Official exam links", body, user, "exams")

def render_programs(user):
    # The featured view and the main catalogue share the same checked dates.
    # Never continue showing a removed listing solely from a hard-coded seed.
    with db() as conn:
        rows = conn.execute("""SELECT o.*,c.checked_at AS review_checked_at,c.availability AS review_availability,
            c.deadline_snapshot AS review_deadline_snapshot,c.url_snapshot AS review_url_snapshot
            FROM opportunities o LEFT JOIN opportunity_checks c ON c.opportunity_id=o.id""").fetchall()
    by_title = {r['title']: r for r in rows}
    programs = [by_title[pr['title']] for pr in FEATURED_PROGRAMS if pr['title'] in by_title]
    def program_cards(items):
        return "".join(
            hover_card(
                f"""<article class="course-card program-card"><span class="tag">{e(pr['type'])}</span>
                <h3>{e(pr['title'])}</h3><p class="provider">{e(pr['provider'])} · {e(pr['country'])}</p>
                <p class="deadline">{e(listing_badge(pr))}</p><p class="listing-review">{e(listing_review_note(pr))}</p><p>{e(pr['summary'])}</p>
                <p class="provider">{e(pr['level'])} · Listed deadline: {e(pr['deadline'])}</p>
                <a class="cta-primary slim" href="{e(anchor_url(pr['url']))}" target="_blank" rel="noopener noreferrer">Source page ↗</a></article>""",
                '', "course-wrap") for pr in items)
    bootcamp_cards = program_cards([pr for pr in programs if pr['type'] == 'Summer bootcamp'])
    other_cards = program_cards([pr for pr in programs if pr['type'] != 'Summer bootcamp'])
    body = f"""<section class="page-hero compact"><p class="eyebrow">Featured programmes</p>
      <h1>Summer bootcamps and more.</h1><p>Discover {len(programs)} programmes, including learning experiences in Rwanda and across Africa. Check each organiser's official page for current dates, eligibility and costs.</p></section>
      <section class="panel-section">
        <div class="program-group" id="summer-bootcamps"><div class="program-group-heading"><p class="eyebrow eyebrow-dark">Learn, lead, grow</p><h2>Summer bootcamps</h2>
          <p class="muted">Explore Isomo Academy and more. Some programmes are free, others charge fees; applications may be closed or not yet announced.</p></div>
          <div class="course-grid">{bootcamp_cards}</div></div>
        <div class="program-group" id="more-programs"><div class="program-group-heading"><p class="eyebrow eyebrow-dark">Keep exploring</p><h2>More programmes and scholarships</h2>
          <p class="muted">Find university preparation, research and scholarship opportunities.</p></div>
          <div class="course-grid">{other_cards}</div></div>
      <p class="muted program-sources-note">Deadlines and eligibility can change — always confirm details and fees on the official page before applying.</p></section>"""
    return page_shell("Featured programs", body, user, "programs")

def render_submit(user, msg: str = "", kind: str = "success"):
    opts = "".join(f"<option>{t}</option>" for t in ["Scholarship","Internship","Competition","Grant","Hackathon","Application","Opportunity"])
    with db() as conn:
        mine = conn.execute("SELECT * FROM opportunity_submissions WHERE user_id=? ORDER BY id DESC LIMIT 10", (user["id"],)).fetchall()
    rows = "".join([f"<li><strong>{e(r['title'])}</strong> <span class='tag'>{e(r['status'])}</span><br><span>{e(r['type'])} · {e(r['deadline'])}</span></li>" for r in mine])
    body = f"""<section class="page-hero compact"><p class="eyebrow">Community submissions</p>
      <h1>Add an opportunity or competition.</h1><p>Found a scholarship, competition or application others should know about? Submit it here. Choose Competition or Hackathon for a contest. The admin reviews every submission before it appears publicly.</p></section>
      <section class="panel-section">{flash(msg,kind) if msg else ''}
      <div class="submit-layout">
        <form method="post" action="/opportunity/submit" class="builder-form">
          <input type="hidden" name="csrf" value="{e(user['csrf'])}">
          <h2>Option 1 — fill in the details</h2>
          <div class="form-row"><label>Type<select name="type">{opts}</select></label>
          <label>Deadline<input name="deadline" placeholder="e.g. 2026-12-31 or Rolling" required></label></div>
          <label>Title<input name="title" required maxlength="200" placeholder="Official opportunity name"></label>
          <div class="form-row"><label>Provider / organisation<input name="provider" required maxlength="160"></label>
          <label>Country<input name="country" required maxlength="100" placeholder="Rwanda / Global"></label></div>
          <label>Eligible level<input name="level" required maxlength="160" placeholder="e.g. Final-year secondary, undergraduates"></label>
          <label>Official URL<input name="url" type="url" required placeholder="https://"></label>
          <label>Short summary<textarea name="summary" required maxlength="1200" placeholder="Who can apply, what it offers, and why it matters"></textarea></label>
          <label>Tags<input name="tags" maxlength="200" placeholder="STEM, women, Africa"></label>
          <button class="cta-primary" type="submit">Submit for review</button>
        </form>
        <div class="builder-panel"><h2>Option 2 — just paste a link</h2>
        <p class="muted">Found an opportunity page? Paste its link. We fetch the title, description and image automatically, then the admin reviews what we found before anything is published.</p>
        <form method="post" action="/opportunity/submit-link" class="builder-form">
          <input type="hidden" name="csrf" value="{e(user['csrf'])}">
          <label>Opportunity link <span class='req'>*</span><input name="url" type="url" required placeholder="https://example.com/scholarship"></label>
          <label>Why should others see it? <span class='optional'>(optional)</span><textarea name="note" maxlength="600" placeholder="A short note for the admin"></textarea></label>
          <button class="cta-primary" type="submit">Fetch &amp; send for review</button>
        </form>
        <h2 style="margin-top:2rem">Your submissions</h2>
        <ul class="clean-list">{rows if rows else '<li>Nothing submitted yet.</li>'}</ul>
        <p class="muted">Pending items are visible only to you and the admin until approved.</p></div>
      </div></section>"""
    return page_shell("Submit an opportunity", body, user, "submit")


def password_control(label: str, field_id: str, name: str, autocomplete: str,
                     minimum: int = 0, placeholder: str = '', show_required: bool = False) -> str:
    """A masked password field with an optional, progressively enhanced reveal button."""
    minimum_attr = f' minlength="{minimum}"' if minimum else ''
    placeholder_attr = f' placeholder="{e(placeholder)}"' if placeholder else ''
    required_mark = " <span class='req'>*</span>" if show_required else ''
    return (f'''<div class="password-control"><label for="{e(field_id)}">{e(label)}{required_mark}'''
            f'''<input required type="password" id="{e(field_id)}" name="{e(name)}" autocomplete="{e(autocomplete)}"{minimum_attr}{placeholder_attr}></label>'''
            f'''<button type="button" hidden class="password-toggle" data-password-toggle data-password-label="{e(label.lower())}" aria-controls="{e(field_id)}" aria-label="Show {e(label.lower())}">Show</button></div>''')


def render_auth(mode: str, msg: str = "", next_url: str = ""):
    is_signup = mode == "signup"; title = "Create your account" if is_signup else "Log in"; action = "/signup" if is_signup else "/login"
    safe_next = next_url if next_url.startswith("/") and not next_url.startswith("//") else ""
    hidden_next = f"<input type='hidden' name='next' value='{e(safe_next)}'>" if safe_next and not is_signup else ""
    if is_signup:
        type_opts = "".join(f"<option value='{t}'>{t}</option>" for t in ACCOUNT_TYPES)
        extra = f"""<label>Full name <span class='req'>*</span><input required name="name" autocomplete="name" placeholder="Your name"></label>
        <label>Phone number <span class='optional'>(optional)</span><input name="phone" type="tel" autocomplete="tel" maxlength="32" placeholder="e.g. +250 7xx xxx xxx"></label>
        <p class='form-hint'>Your registration contact details are private to you and the owner admin. Only your name, email and password are required.</p>
        <label>I am a... <span class='optional'>(optional)</span><select name="account_type"><option value=''>Prefer not to say</option>{type_opts}</select></label>
        <label>Career / field of interest <span class='optional'>(optional)</span><input name="career" maxlength="120" placeholder="e.g. Medicine, Engineering, Law, Arts"></label>
        <label>Education level <span class='optional'>(optional)</span><input name="education_level" maxlength="80" placeholder="e.g. Senior 5, A-Level, undergraduate"></label>"""
    else:
        extra = ''
    switch = "Already have an account? <a href='/login'>Log in</a>." if is_signup else "New here? <a href='/signup'>Create an account</a>."
    forgot = "" if is_signup else "<p class='muted'><a href='/forgot-password'>Forgot password?</a></p>"
    email_hint = ''
    if is_signup:
        proof = 'verification code' if selected_email_provider() == 'brevo' else 'verification link'
        email_hint = f"<p class='form-hint'>Account verification uses email, not SMS. Check your inbox and spam folder for a {proof}.</p>"
        if selected_email_provider() == 'brevo':
            email_hint += "<p class='form-hint'>Brevo delivers account emails and may track email opens and clicks. Never share your code.</p>"
    password = password_control('Password', 'signup-password' if is_signup else 'login-password', 'password',
                                'new-password' if is_signup else 'current-password', 8,
                                'At least 8 characters', show_required=True)
    google_button = ("<div class='google-auth'><a class='google-signin' href='/auth/google/start' rel='nofollow' aria-label='Sign in with Google'>"
                     "<img src='/static/images/google-signin.png' width='180' height='40' alt=''></a>"
                     "<p class='form-hint'>Google handles sign-in. Existing accounts must be connected from Account settings first.</p></div>" if google_signin_ready() else '')
    body = f"""<section class="auth-wrap"><form class="auth-card" method="post" action="{action}"><p class="eyebrow eyebrow-dark">Secure workspace</p><h1>{title}</h1>{flash(msg,'error') if msg else ''}{google_button}{hidden_next}{extra}<label>Email <span class='req'>*</span><input required type="email" name="email" autocomplete="email" placeholder="you@example.com"></label>{email_hint}{password}<button class="cta-primary auth-button" type="submit">{title}</button>{forgot}<p class="muted">{switch}</p></form></section>"""
    return page_shell(title, body, None)

def render_notice(title: str, message: str, user=None):
    body = f"""<section class='auth-wrap'><div class='auth-card'><p class='eyebrow eyebrow-dark'>70Scholar</p><h1>{e(title)}</h1><p>{e(message)}</p><div class='form-actions'><a class='cta-primary' href='/login'>Log in</a><a class='ghost-button' href='/'>Home</a></div></div></section>"""
    return page_shell(title, body, user)

def render_verify_email(msg: str = ''):
    body = f"""<section class='auth-wrap'><form class='auth-card' method='post' action='/verify-email'><p class='eyebrow eyebrow-dark'>Account verification</p><h1>Verify your email</h1>{flash(msg,'error') if msg else ''}<p class='muted'>Paste the verification code from your 70Scholar email. Do not share it.</p><label>Verification code<input required name='code' type='text' maxlength='100' autocomplete='one-time-code' autocapitalize='characters' spellcheck='false'></label><button class='cta-primary auth-button' type='submit'>Verify email</button><p class='muted'><a href='/login'>Back to login</a></p></form></section>"""
    return page_shell('Verify email', body, None)


def render_forgot_password(msg: str = ""):
    proof = 'code' if selected_email_provider() == 'brevo' else 'link'
    body = f"""<section class='auth-wrap'><form class='auth-card' method='post' action='/forgot-password'><p class='eyebrow eyebrow-dark'>Account recovery</p><h1>Reset your password</h1>{flash(msg,'success') if msg else ''}<p class='muted'>Enter your account email. We will send a reset {proof}.</p><label>Email<input required type='email' name='email' autocomplete='email'></label><button class='cta-primary auth-button' type='submit'>Send reset {proof}</button><p class='muted'><a href='/login'>Back to login</a></p></form></section>"""
    return page_shell("Forgot password", body, None)


def render_reset_password(token: str, msg: str = ""):
    password = password_control('New password', 'reset-password', 'password', 'new-password', 8)
    proof = (f"<input type='hidden' name='token' value='{e(token)}'>" if token else
             "<label>Reset code<input required name='code' type='text' maxlength='100' autocomplete='one-time-code' autocapitalize='characters' spellcheck='false'></label><p class='form-hint'>Paste the code from your email. Do not share it.</p>")
    body = f"""<section class='auth-wrap'><form class='auth-card' method='post' action='/reset-password'><p class='eyebrow eyebrow-dark'>Account recovery</p><h1>Choose a new password</h1>{flash(msg,'error') if msg else ''}{proof}{password}<button class='cta-primary auth-button' type='submit'>Reset password</button></form></section>"""
    return page_shell("Reset password", body, None)

def render_account(user, msg=""):
    proof = 'code' if selected_email_provider() == 'brevo' else 'link'
    access_explanation = ('You have access because the owner granted it.' if user['admin_approved'] else
        'You signed in with Google; 70Scholar has not independently verified this email address.')
    email_status = ("<p class='muted'>Email verified by 70Scholar.</p>" if user['email_verified'] else
        f"<p class='muted'>Your email is not independently verified. {e(access_explanation)}</p><form method='post' action='/account/verify-email' class='builder-form'><input type='hidden' name='csrf' value='{e(user['csrf'])}'><button class='ghost-button' type='submit'>Send a verification {proof}</button></form>")
    if user['google_linked']:
        google_panel = "<h2>Google sign-in</h2><p class='muted'>A Google account is connected. Your Google password is never collected by 70Scholar.</p>"
    elif google_signin_ready():
        google_panel = (f"<h2>Google sign-in</h2><p class='muted'>Connect a Google account with the same email. "
            "This requires your current 70Scholar sign-in and does not merge accounts automatically. "
            "Your existing account's verification or owner-grant requirement still applies.</p>"
            f"<form method='post' action='/account/google/connect' class='builder-form'><input type='hidden' name='csrf' value='{e(user['csrf'])}'>"
            "<button class='google-signin' type='submit' aria-label='Sign in with Google to connect your account'>"
            "<img src='/static/images/google-signin.png' width='180' height='40' alt=''></button></form>")
    else:
        google_panel = ''
    photo = user["profile_photo_url"] if "profile_photo_url" in user.keys() else ""
    if photo:
        avatar = f"<img src='{e(photo)}' alt='Profile photo'>"
    else:
        initials = ''.join([part[0].upper() for part in user['name'].split()[:2]]) or 'U'
        avatar = f"<span>{e(initials)}</span>"
    body = f"""
    <section class='page-hero compact'><p class='eyebrow'>Account settings</p><h1>Your profile and security.</h1><p>Update your display name, profile photo, and password.</p></section>
    <section class='account-grid'>
      {flash(msg,'success') if msg else ''}
      <div class='account-card'>
        <div class='profile-avatar' id='profileAvatar'>{avatar}</div>
        <h2>{e(user['name'])}</h2><p class='muted'>{e(user['email'])}</p>{email_status}
        <div class='upload-box profile-upload' data-account-csrf='{e(user['csrf'])}'>
          <h3>Profile photo</h3><p>Upload a square photo or logo for your builder profile. Max 10 MB.</p>
          <input type='file' id='profilePhoto' accept='image/*'>
          <button class='ghost-button' type='button' id='uploadProfilePhoto'>Upload profile photo</button>
          <p class='upload-status' id='profileUploadStatus'></p>
        </div>
      </div>
      <div class='builder-panel'>
        <form method='post' action='/account/name' class='builder-form'>
          <input type='hidden' name='csrf' value='{e(user['csrf'])}'>
          <h2>Change account name</h2>
          <label>Display name<input required name='name' value='{e(user['name'])}'></label>
          <button class='cta-primary' type='submit'>Save name</button>
        </form>
        <hr class='soft-divider'>
        <form method='post' action='/account/password' class='builder-form'>
          <input type='hidden' name='csrf' value='{e(user['csrf'])}'>
          <h2>Change password</h2>
          {"<p class='form-hint'>If you joined using Google and never set a 70Scholar password, do not enter your Google password here. Verify your email and use Forgot password when email delivery is available.</p>" if user['google_linked'] else ''}
          {password_control('Current password', 'account-current-password', 'current_password', 'current-password')}
          {password_control('New password', 'account-new-password', 'new_password', 'new-password', 8)}
          <button class='cta-primary' type='submit'>Update password</button>
        </form>
        {f"<hr class='soft-divider'>{google_panel}" if google_panel else ''}
      </div>
    </section>
    """
    return page_shell("Account", body, user, "account")

# Keep the existing records and bookmarks in one durable table. The two views
# classify each listing in one place, so moving a card does not delete or copy it.
LISTING_TYPES = ('Scholarship', 'Internship', 'Competition', 'Grant', 'Hackathon',
                 'Application', 'Opportunity', 'Summer bootcamp', 'Summer program', 'Research program')
COMPETITION_TYPES = frozenset(('competition', 'competitions', 'contest', 'contests',
                               'olympiad', 'olympiads', 'hackathon', 'hackathons',
                               'tournament', 'tournaments', 'challenge', 'challenges'))
COMPETITION_TITLE = re.compile(r'\b(?:competitions?|contests?|olympiads?|hackathons?|tournaments?)\b', re.I)


def is_competition_listing(item) -> bool:
    typ = (item['type'] or '').strip().lower()
    if typ in COMPETITION_TYPES:
        return True
    # A few legacy listings were labelled Grant or Opportunity even though the
    # title explicitly identifies a contest (e.g. a competition offering a grant).
    # Preserve clearly classified scholarships and internships as the owner set them.
    return typ in ('', 'grant', 'opportunity', 'application', 'other') and bool(
        COMPETITION_TITLE.search(item['title'] or ''))


def is_hackathon_listing(item) -> bool:
    return (item['type'] or '').strip().lower() in ('hackathon', 'hackathons') or bool(
        re.search(r'\bhackathons?\b', item['title'] or '', re.I))


def level_search_terms(value: str):
    """Recognise common level wording without claiming individual eligibility."""
    folded = value.strip().lower()
    groups = (
        (('secondary','high school','high-school','highschool'), ('secondary','high school','high-school','highschool')),
        (('undergraduate','undergrad','bachelor','bachelors'), ('undergraduate','undergrad','bachelor')),
        (("master's",'masters','master','postgraduate'), ('master','postgraduate')),
        (('doctoral','doctorate','phd','ph.d'), ('doctoral','doctorate','phd','ph.d')),
    )
    return next((terms for aliases, terms in groups if folded in aliases), (folded,))


def render_listings(user, query, competitions=False):
    def field(name, limit=120): return (query.get(name, [''])[0] or '').strip()[:limit]
    q, typ = field('q'), field('type', 80)
    country, level, deadline = field('country'), field('level'), field('deadline', 20)
    if deadline not in ('upcoming', 'next30', 'past', 'unspecified'): deadline = ''
    def sel(value): return 'selected' if typ.lower() == value.lower() else ''
    if competitions:
        title, path, active = 'Competitions', '/competitions', 'competitions'
        eyebrow, heading = 'Competition finder', 'Competitions, olympiads and contests.'
        intro = 'Explore international competitions, hackathons and other contests. Check the official page for current dates, costs and eligibility.'
        cross_link = '<a href="/opportunities">Browse scholarships, internships and grants →</a> · <a href="/submit">Suggest a competition</a>'
        options = f'''<option value="">All competitions</option><option {sel('Competition')} value="Competition">Competitions &amp; olympiads</option><option {sel('Hackathon')} value="Hackathon">Hackathons</option>'''
        placeholder = 'Search physics, maths, country, level...'
        empty = 'No competitions match your search.'
    else:
        title, path, active = 'Opportunities', '/opportunities', 'opportunities'
        eyebrow, heading = 'Opportunity finder', 'Scholarships, internships and grants.'
        intro = 'Find scholarships, summer programmes and bootcamps here. Application status, dates, costs and eligibility can change; check the official page before applying.'
        cross_link = '<a href="/competitions">Looking for competitions? Explore competitions →</a>'
        options = f'''<option value="">All types</option><option {sel('Scholarship')} value="Scholarship">Scholarships</option><option {sel('Internship')} value="Internship">Internships</option><option {sel('Grant')} value="Grant">Grants</option><option {sel('Summer bootcamp')} value="Summer bootcamp">Summer bootcamps</option><option {sel('Summer program')} value="Summer program">Summer programmes</option>'''
        placeholder = 'Search Rwanda, AI, climate, internship...'
        empty = 'No opportunities match your search.'
    params, where = [], ['1=1']
    if q:
        like = f'%{q.lower()}%'
        where.append('(LOWER(o.title) LIKE ? OR LOWER(o.provider) LIKE ? OR LOWER(o.country) LIKE ? OR LOWER(o.level) LIKE ? OR LOWER(o.tags) LIKE ? OR LOWER(o.summary) LIKE ?)')
        params += [like] * 6
    if country:
        where.append('LOWER(o.country) LIKE ?'); params.append(f'%{country.lower()}%')
    if level:
        terms = level_search_terms(level)
        where.append('(' + ' OR '.join('LOWER(o.level) LIKE ?' for _ in terms) + ')')
        params.extend(f'%{term}%' for term in terms)
    # Classify competitions after lookup so legacy contest grants stay together.
    if typ and not competitions:
        where.append('o.type=?'); params.append(typ)
    with db() as conn:
        rows = conn.execute(f"""SELECT o.*,c.checked_at AS review_checked_at,c.availability AS review_availability,
            c.deadline_snapshot AS review_deadline_snapshot,c.url_snapshot AS review_url_snapshot
            FROM opportunities o LEFT JOIN opportunity_checks c ON c.opportunity_id=o.id
            WHERE {' AND '.join(where)} ORDER BY o.deadline ASC""", params).fetchall()
        bookmarks = {r['opportunity_id'] for r in conn.execute('SELECT opportunity_id FROM bookmarks WHERE user_id=?', (user['id'],)).fetchall()} if user else set()
    items = [item for item in rows if is_competition_listing(item) == competitions and deadline_matches(item, deadline)]
    if competitions and typ.lower() in ('hackathon', 'hackathons'):
        items = [item for item in items if is_hackathon_listing(item)]
    elif competitions and typ.lower() in ('competition', 'competitions', 'contest', 'olympiad', 'tournament', 'challenge'):
        items = [item for item in items if not is_hackathon_listing(item)]
    return_query = urlencode({k: v for k, v in {'q': q, 'type': typ, 'country': country, 'level': level, 'deadline': deadline}.items() if v})
    return_to = path + ('?' + return_query if return_query else '')
    cards = []
    for item in items:
        if user:
            saved = item['id'] in bookmarks
            save_button = f'''<form method="post" action="/bookmark" class="inline-form"><input type="hidden" name="csrf" value="{e(user['csrf'])}"><input type="hidden" name="opportunity_id" value="{item['id']}"><input type="hidden" name="return_to" value="{e(return_to)}"><button class="ghost-button" type="submit" title="{'Remove from saved items and tracker' if saved else 'Save to your private tracker'}">{'Saved ✓' if saved else 'Save'}</button></form>'''
        else:
            save_button = "<a class='ghost-button' href='/login'>Log in to save</a>"
        display_type = item['type']
        if competitions and (item['type'] or '').strip().lower() not in COMPETITION_TYPES:
            display_type = 'Competition · ' + (item['type'] or 'Listing')
        source_label = 'Official source ↗' if current_listing_review(item)[0] else 'Source page ↗'
        cards.append(f'''<article class="listing-card"><div class="listing-top"><span class="tag">{e(display_type)}</span><span class="deadline">{e(listing_badge(item))}</span></div><h3>{e(item['title'])}</h3><p class="provider">{e(item['provider'])} · {e(item['country'])}</p><p class="listing-review">{e(listing_review_note(item))}</p><p>{e(item['summary'])}</p><dl class="mini-meta"><div><dt>Level</dt><dd>{e(item['level'])}</dd></div><div><dt>Listed deadline</dt><dd>{e(item['deadline'])}</dd></div></dl><p class="source">Source: {e(item['source'])}</p><div class="card-actions"><a class="cta-primary slim" target="_blank" rel="noopener noreferrer" href="{e(anchor_url(item['url']))}">{source_label}</a>{save_button}</div></article>''')
    deadline_options = ''.join(f'<option value="{value}" {"selected" if deadline == value else ""}>{label}</option>' for value, label in (
        ('', 'All dates'), ('upcoming', 'Upcoming listed dates'), ('next30', 'Next 30 days'),
        ('past', 'Past dates or closed cycles'), ('unspecified', 'No clear listed date')))
    cards_html = ''.join(cards) if cards else f'<p class="empty">{e(empty)} Try a different search.</p>'
    body = f'''<section class="page-hero compact"><p class="eyebrow">{eyebrow}</p><h1>{heading}</h1><p>{intro}</p><p class="finder-link">{cross_link}</p></section>
    <section class="panel-section"><form class="filter-bar" method="get" action="{path}"><label>Search<input type="search" name="q" maxlength="120" value="{e(q)}" placeholder="{e(placeholder)}"></label><label>Type<select name="type">{options}</select></label><label>Country or region<input type="search" name="country" maxlength="120" value="{e(country)}" placeholder="e.g. Rwanda"></label><label>Education level<input type="search" name="level" list="level-suggestions" maxlength="120" value="{e(level)}" placeholder="e.g. secondary"><datalist id="level-suggestions"><option value="secondary"><option value="undergraduate"><option value="masters"><option value="doctoral"></datalist></label><label>Deadline<select name="deadline">{deadline_options}</select></label><button class="cta-primary slim" type="submit">Filter</button><a class="ghost-button slim" href="{path}">Clear</a></form><p class="filter-hint">Country and level match listing text, including some common level synonyms; they do not determine eligibility. Date filters use listed dates in UTC; an upcoming date does not prove applications are open. Confirm details with the official organiser.</p><p class="filter-hint">{len(items)} result{'s' if len(items) != 1 else ''}. <a href="/tracker">Open your private application tracker</a>. Clicking Saved ✓ removes that item and its tracker entry.</p><div class="listing-grid">{cards_html}</div></section>'''
    return page_shell(title, body, user, active)


def render_opportunities(user, query):
    return render_listings(user, query, competitions=False)


def render_competitions(user, query):
    return render_listings(user, query, competitions=True)


TRACKER_STATUSES = {'saved': 'Saved', 'preparing': 'Preparing', 'applied': 'Applied', 'awaiting': 'Awaiting decision'}
REMINDER_CHOICES = (0, 1, 3, 7, 14)


def saved_tracker_rows(conn, user_id):
    # Existing bookmarks automatically appear as "Saved"; no data migration or
    # copy is necessary. Every join and write is scoped to the signed-in user.
    return conn.execute("""SELECT o.*,b.created_at AS saved_at,
        COALESCE(t.status,'saved') AS tracker_status,COALESCE(t.reminder_days,0) AS reminder_days,
        c.checked_at AS review_checked_at,c.availability AS review_availability,
        c.deadline_snapshot AS review_deadline_snapshot,c.url_snapshot AS review_url_snapshot
        FROM bookmarks b JOIN opportunities o ON o.id=b.opportunity_id
        LEFT JOIN application_tracker t ON t.user_id=b.user_id AND t.opportunity_id=b.opportunity_id
        LEFT JOIN opportunity_checks c ON c.opportunity_id=o.id
        WHERE b.user_id=? ORDER BY o.deadline ASC,o.id ASC""", (user_id,)).fetchall()


def tracker_reminder(item, today: date | None = None) -> str:
    """A notice shown only when visiting; never schedules or sends email."""
    days_before = _row_value(item, 'reminder_days', 0) or 0
    if not days_before or _row_value(item, 'tracker_status', 'saved') not in ('saved', 'preparing'):
        return ''
    _, availability = current_listing_review(item)
    listed = listed_deadline_date(item['deadline'])
    if not listed or availability == 'closed': return ''
    days = (listed - (today or datetime.now(timezone.utc).date())).days
    if days < 0 or days > days_before: return ''
    when = 'today' if days == 0 else f'in {days} day' + ('s' if days != 1 else '')
    return f'Listed date is {when} (UTC). Confirm the exact deadline and time zone with the organiser.'


def render_tracker(user, message=''):
    with db() as conn:
        saved = saved_tracker_rows(conn, user['id'])
    cards = []
    for item in saved:
        status = item['tracker_status'] if item['tracker_status'] in TRACKER_STATUSES else 'saved'
        reminder_days = item['reminder_days'] if item['reminder_days'] in REMINDER_CHOICES else 0
        status_options = ''.join(f'<option value="{key}" {"selected" if key == status else ""}>{e(label)}</option>' for key, label in TRACKER_STATUSES.items())
        reminder_options = ''.join(f'<option value="{n}" {"selected" if n == reminder_days else ""}>{"Off" if n == 0 else str(n) + (" day" if n == 1 else " days") + " before"}</option>' for n in REMINDER_CHOICES)
        reminder = tracker_reminder(item)
        timing_note = ''
        if reminder_days and not listed_deadline_date(item['deadline']):
            timing_note = '<p class="tracker-hint">This listing has no clear date, so a reminder cannot appear until its date is updated.</p>'
        elif reminder_days and current_listing_review(item)[1] == 'closed':
            timing_note = '<p class="tracker-hint">Reminders are paused while the listing is marked closed at the last check.</p>'
        elif reminder_days and status in ('applied', 'awaiting'):
            timing_note = '<p class="tracker-hint">Deadline reminders are paused after you mark an application applied or awaiting decision.</p>'
        cards.append(f'''<li class="tracker-item"><h3>{e(item['title'])}</h3><p class="provider">{'Competition' if is_competition_listing(item) else 'Opportunity'} · {e(item['country'])}</p><p><strong>{e(listing_badge(item))}</strong> · {e(item['deadline'])}</p><p class="listing-review">{e(listing_review_note(item))}</p>{f'<p class="tracker-reminder">{e(reminder)}</p>' if reminder else ''}{timing_note}<p><a target="_blank" rel="noopener noreferrer" href="{e(anchor_url(item['url']))}">Open source page ↗</a></p><form method="post" action="/tracker/update" class="builder-form"><input type="hidden" name="csrf" value="{e(user['csrf'])}"><input type="hidden" name="opportunity_id" value="{item['id']}"><div class="form-row"><label>Application status<select name="status">{status_options}</select></label><label>On-site deadline reminder<select name="reminder_days">{reminder_options}</select></label></div><button class="cta-primary slim" type="submit">Update tracker</button></form><form method="post" action="/bookmark" class="tracker-remove"><input type="hidden" name="csrf" value="{e(user['csrf'])}"><input type="hidden" name="opportunity_id" value="{item['id']}"><input type="hidden" name="return_to" value="/tracker"><button class="ghost-button danger slim" type="submit">Remove saved item</button></form></li>''')
    body = f'''<section class="page-hero compact"><p class="eyebrow">Your private workspace</p><h1>Application tracker.</h1><p>Keep track of the opportunities and competitions you save. Your progress is private to your account.</p></section><section class="panel-section tracker-page">{flash(message, 'success') if message else ''}<p>Choose a status and, optionally, an on-site reminder. Reminders appear only when you visit your dashboard or this page during the selected period. They are not emails, texts or push notifications.</p><p class="tracker-hint">Reminders use the listed calendar date in UTC and pause after you apply or when a listing is marked closed. If a date is unclear, there is no reminder. Always check the exact deadline, time zone and current status with the organiser. Removing a saved item also removes its tracker entry and reminder.</p><ul class="tracker-list">{''.join(cards) if cards else '<li class="empty">Nothing saved yet. Browse opportunities or competitions and choose Save.</li>'}</ul><p class="tracker-links"><a href="/opportunities">Browse opportunities</a> · <a href="/competitions">Browse competitions</a> · <a href="/dashboard">Back to dashboard</a></p></section>'''
    return page_shell('Application tracker', body, user, 'dashboard')


def render_dashboard(user):
    with db() as conn:
        projects = conn.execute("SELECT * FROM projects WHERE user_id=? ORDER BY updated_at DESC", (user['id'],)).fetchall()
        saved = saved_tracker_rows(conn, user['id'])
        pledges = conn.execute("SELECT pl.*,p.title FROM pledges pl JOIN projects p ON p.id=pl.project_id WHERE pl.user_id=? ORDER BY pl.id DESC", (user['id'],)).fetchall()
        inbox = conn.execute("SELECT m.*,p.title FROM project_messages m JOIN projects p ON p.id=m.project_id WHERE p.user_id=? AND m.status='visible' ORDER BY m.id DESC LIMIT 8", (user['id'],)).fetchall()
        names = _registered_names(conn)
    project_cards = [f"<article class='mini-card'><span class='tag'>{e(p['status'].replace('_',' ').title())}</span><h3>{e(p['title'])}</h3><p>{e(p['summary'])}</p><a href='/workspace?edit={p['id']}'>Continue work →</a></article>" for p in projects]
    def saved_cards(items):
        return [f"<li><a target='_blank' rel='noopener noreferrer' href='{e(anchor_url(o['url']))}'>{e(o['title'])}</a><span>{e(listing_badge(o))}</span></li>" for o in items]
    saved_opportunities = saved_cards([o for o in saved if not is_competition_listing(o)])
    saved_competitions = saved_cards([o for o in saved if is_competition_listing(o)])
    reminder_cards = [f"<li><strong>{e(o['title'])}</strong><span>{e(tracker_reminder(o))}</span></li>" for o in saved if tracker_reminder(o)]
    pledge_cards = [f"<li>{money(pl['amount'])} for <a href='/project?id={pl['project_id']}'>{e(redact_public_text(pl['title'], names))}</a><span>{e(pl['status'].replace('_',' '))}</span></li>" for pl in pledges]
    inbox_cards = [f"<li><a href='/project?id={m['project_id']}'>{e(redact_public_text(m['title'], names))}</a><span>Community member: {e(redact_public_text(m['message'][:100], names))}</span></li>" for m in inbox]
    access_note = ('Email verified' if user['email_verified'] else
        'Access granted by the owner; email not yet verified' if user['admin_approved'] else
        'Signed in with Google; email not independently verified by 70Scholar')
    body = f"""<section class='page-hero compact dashboard-hero'><p class='eyebrow'>Welcome back</p><h1>Continue your unfinished work.</h1><p>Your saved opportunities, drafts, uploads and funding activity live here.</p><a href='/workspace' class='cta-primary'>Open builder workspace →</a></section>
    <section class='dashboard-grid'><div class='flash info'>{e(access_note)}.</div><div class='dash-panel large'><div class='panel-head'><h2>Your projects</h2><a href='/workspace'>New project</a></div><div class='mini-grid'>{''.join(project_cards) if project_cards else '<p class="empty">No drafts yet. Start one in the workspace.</p>'}</div></div>
    <div class='dash-panel'><h2>Saved opportunities</h2><ul class='clean-list'>{''.join(saved_opportunities) if saved_opportunities else '<li>No saved opportunities yet.</li>'}</ul></div>
    <div class='dash-panel'><h2>Saved competitions</h2><ul class='clean-list'>{''.join(saved_competitions) if saved_competitions else '<li>No saved competitions yet.</li>'}</ul></div>
    <div class='dash-panel'><h2>Application tracker</h2><p class='muted'>Your private statuses and optional on-site deadline reminders.</p><ul class='clean-list'>{''.join(reminder_cards) if reminder_cards else '<li>No deadline reminders are due right now.</li>'}</ul><p class='tracker-hint'>Shown here only when you visit; no email or phone alerts.</p><a href='/tracker'>Open your tracker →</a></div>
    <div class='dash-panel'><h2>Your funding activity</h2><p class='muted'>Pending means a payment has not yet been confirmed by the owner.</p><ul class='clean-list'>{''.join(pledge_cards) if pledge_cards else '<li>No support records yet.</li>'}</ul></div>
    <div class='dash-panel'><h2>Project messages</h2><ul class='clean-list'>{''.join(inbox_cards) if inbox_cards else '<li>No questions yet.</li>'}</ul><a href='/messages'>Open messages →</a></div>
    <div class='dash-panel'><h2>Builder checklist</h2><ol class='check-list'><li>Save an opportunity.</li><li>Create a project draft.</li><li>Upload a prototype without private details.</li><li>Submit for owner review.</li></ol></div></section>"""
    return page_shell('Dashboard', body, user, 'dashboard')


def render_workspace(user, query):
    edit_id = query.get('edit', [''])[0]
    mode = 'full' if query.get('mode', ['guided'])[0] == 'full' else 'guided'
    with db() as conn:
        projects = conn.execute('SELECT * FROM projects WHERE user_id=? ORDER BY updated_at DESC', (user['id'],)).fetchall()
        project = conn.execute('SELECT * FROM projects WHERE id=? AND user_id=?', (int(edit_id), user['id'])).fetchone() if edit_id.isdigit() else None
        assets = conn.execute('SELECT * FROM assets WHERE project_id=? ORDER BY id DESC', (project['id'],)).fetchall() if project else []
    side = ''.join(f"<a class='project-link {'active' if project and row['id']==project['id'] else ''}' href='/workspace?edit={row['id']}'><strong>{e(row['title'])}</strong><span>{e(row['status'].replace('_',' ').title())} · {e(row['updated_at'][:10])}</span></a>" for row in projects)
    def val(key, default=''):
        return e(project[key]) if project else default
    status = project['status'] if project else 'draft'
    query_base = f"edit={project['id']}&amp;" if project else ''
    if project:
        asset_items = ''.join(f"<li><a href='/download?id={a['id']}'>{e(a['filename'])}</a><span>{a['size']//1024+1} KB</span></li>" for a in assets)
        asset_box = f"""<div class='upload-box' data-project-id='{project['id']}' data-csrf='{e(user['csrf'])}' data-max-upload='{MAX_UPLOAD_BYTES}'><h3>Upload project files</h3><p>Each file may be up to 10 MB. Do not include names, contact details or other private information in filenames, images, videos or documents. The owner must manually inspect every file. Uploading to a published project sends it back for review.</p><input type='file' id='assetFile' accept='image/*,video/*,.zip,.pdf,.apk,.py,.js,.html,.css'><button class='ghost-button' type='button' id='uploadAsset'>Upload file</button><p class='upload-status' id='uploadStatus'></p><ul class='clean-list asset-list'>{asset_items or '<li>No uploaded files yet.</li>'}</ul></div>"""
    else:
        asset_box = "<div class='upload-box'><h3>Attach files after saving</h3><p>Save your project first, then reopen it to upload a prototype, image, video or document.</p></div>"
    mode_label = 'Guided steps' if mode == 'guided' else 'Full form'
    body = f"""<section class='page-hero compact'><p class='eyebrow'>Builder workspace</p><h1>Build your project, your way.</h1><p>Choose guided steps or the complete form. Projects and any later changes are reviewed by the owner before publication.</p></section>
    <section class='workspace-grid'><aside class='project-sidebar'><a href='/workspace' class='cta-primary slim full'>+ New project</a><div class='side-list'>{side or '<p class="empty">Your drafts will appear here.</p>'}</div></aside><div class='builder-panel'>
    <div class='form-mode-switch' aria-label='Project form mode'><a class='{'selected' if mode=='guided' else ''}' href='/workspace?{query_base}mode=guided'>Guided steps</a><a class='{'selected' if mode=='full' else ''}' href='/workspace?{query_base}mode=full'>Full form</a></div>
    <p class='muted'>Using {mode_label}. Save or submit your work before switching forms. Your registration contact details are never shown to other users.</p>
    <form method='post' action='/project/save' class='builder-form project-builder' {'data-wizard="true"' if mode=='guided' else ''}>
      <input type='hidden' name='csrf' value='{e(user['csrf'])}'><input type='hidden' name='project_id' value='{project['id'] if project else ''}'>
      <fieldset class='wizard-step'><legend><span>01</span> The idea</legend><div class='form-row'><label>Project title<input required name='title' maxlength='160' value='{val('title')}' placeholder='e.g. Revision Cards App'></label><label>Category<input required name='category' maxlength='80' value='{val('category')}' placeholder='Education, climate, technology...'></label></div><label>Short summary<textarea required name='summary' maxlength='600' rows='4' placeholder='What problem does this solve, and who benefits?'>{val('summary')}</textarea></label></fieldset>
      <fieldset class='wizard-step'><legend><span>02</span> The plan</legend><label>Project description / pitch<textarea required name='details' maxlength='10000' rows='9' placeholder='Describe the problem, solution, users, current stage and how funding will help.'>{val('details')}</textarea></label><p class='muted'>For review: at least 40 characters in your summary and 120 in the description. Do not include contact details or names.</p></fieldset>
      <fieldset class='wizard-step'><legend><span>03</span> Funding</legend><div class='form-row'><label>Funding goal (USD)<input type='number' min='0' max='10000000' step='0.01' name='goal_amount' value='{val('goal_amount','0') or '0'}'></label><label>Optional sale price / licence (USD)<input type='number' min='0' max='10000000' step='0.01' name='price' value='{val('price','0') or '0'}'></label></div><p class='muted'>Supporters pay through an owner-configured link when available. The owner separately decides how to support founders. No payment is guaranteed.</p></fieldset>
      <fieldset class='wizard-step'><legend><span>04</span> Save or request review</legend><label>Visibility<select name='status'><option value='draft' {'selected' if status not in ('public','pending_review') else ''}>Private draft</option><option value='public' {'selected' if status in ('public','pending_review') else ''}>Submit for owner review</option></select></label><p class='muted'>The owner checks your project text and all uploads before approval. Editing or adding a file to a published project takes it offline for another review.</p></fieldset>
      <div class='wizard-controls' hidden><button class='ghost-button' type='button' data-wizard-prev>← Back</button><span data-wizard-progress aria-live='polite'></span><button class='ghost-button' type='button' data-wizard-next>Next →</button></div>
      <div class='form-actions'><button class='cta-primary' type='submit' data-wizard-submit>Save project</button><a class='cta-secondary dark' href='/marketplace'>View marketplace</a></div>
    </form>{asset_box}</div></section>"""
    return page_shell('Workspace', body, user, 'workspace')


def public_projects(conn):
    return conn.execute("""SELECT p.*, COALESCE((SELECT SUM(pl.amount) FROM pledges pl
        WHERE pl.project_id=p.id AND pl.status='paid_confirmed'),0) AS pledged
        FROM projects p WHERE p.status='public' ORDER BY p.updated_at DESC""").fetchall()


def render_messages(user):
    with db() as conn:
        owned = conn.execute("SELECT m.*,p.title FROM project_messages m JOIN projects p ON p.id=m.project_id WHERE p.user_id=? AND m.status='visible' ORDER BY m.id DESC", (user['id'],)).fetchall()
        sent = conn.execute("SELECT m.*,p.title FROM project_messages m JOIN projects p ON p.id=m.project_id WHERE m.user_id=? AND p.user_id<>? AND m.status='visible' ORDER BY m.id DESC", (user['id'],user['id'])).fetchall()
        names = _registered_names(conn)
    def items(rows, own):
        return ''.join(f"<li><strong>{'Community member' if own else 'You'}</strong> · <a href='/project?id={m['project_id']}'>{e(redact_public_text(m['title'],names))}</a><span>{e(m['created_at'][:10])}</span><p>{e(redact_public_text(m['message'],names))}</p></li>" for m in rows)
    body=f"""<section class='page-hero compact messages-hero'><p class='eyebrow'>Project conversations</p><h1>Your project messages.</h1><p>Messages use a community alias. Contact details are not shared with builders or supporters.</p></section>
    <section class='messages-grid'><div class='dash-panel'><h2>Questions about your projects</h2><ul class='clean-list message-list'>{items(owned,True) or '<li>No questions yet.</li>'}</ul></div><div class='dash-panel'><h2>Messages you sent</h2><ul class='clean-list message-list'>{items(sent,False) or '<li>No messages sent yet.</li>'}</ul></div></section>"""
    return page_shell('Messages', body, user, 'messages')


def render_marketplace(user):
    with db() as conn:
        projects = public_projects(conn)
        names = _registered_names(conn)
    cards=[]
    for p in projects:
        goal=float(p['goal_amount'] or 0); total=float(p['pledged'] or 0); percent=min(100,int(total/goal*100)) if goal else 0
        sale = f"<span class='sale-pill'>Licence: {money(p['price'])}</span>" if float(p['price'] or 0)>0 else ''
        title=e(redact_public_text(p['title'],names)); summary=e(redact_public_text(p['summary'],names)); category=e(redact_public_text(p['category'],names))
        cards.append(f"<article class='market-card'><div class='listing-top'><span class='tag'>{category}</span>{sale}</div><h3><a href='/project?id={p['id']}'>{title}</a></h3><p class='provider'>Student project</p><p>{summary}</p><div class='progress'><span style='width:{percent}%'></span></div><p class='progress-copy'>{money(total)} owner-confirmed of {money(goal)} goal</p><a class='cta-primary slim' href='/project?id={p['id']}'>View project →</a><a class='ghost-button slim' href='/project?id={p['id']}#project-chat'>Ask a question</a></article>")
    body=f"""<section class='page-hero compact marketplace-hero'><p class='eyebrow'>Project marketplace</p><h1>Small projects deserve support.</h1><p>Explore projects reviewed by the owner. Ask questions without exchanging personal details, or support a project when the owner payment link is available.</p><a href='/workspace' class='cta-primary'>Submit a project →</a></section><section class='panel-section'><div class='listing-grid market-grid'>{''.join(cards) if cards else '<p class="empty">No projects have been approved yet.</p>'}</div></section>"""
    return page_shell('Marketplace', body, user, 'marketplace')


def render_project_detail(user, project_id):
    if not project_id.isdigit(): return page_shell('Project not found', "<section class='panel-section'>Project not found.</section>", user)
    with db() as conn:
        p = conn.execute("""SELECT p.*,COALESCE((SELECT SUM(amount) FROM pledges pl WHERE pl.project_id=p.id AND pl.status='paid_confirmed'),0) pledged FROM projects p WHERE p.id=? AND p.status='public'""", (int(project_id),)).fetchone()
        if not p: return page_shell('Project not found', "<section class='panel-section'>Project not found or not public.</section>", user)
        assets = conn.execute('SELECT * FROM assets WHERE project_id=? ORDER BY id DESC', (p['id'],)).fetchall()
        pledges = conn.execute("SELECT amount,created_at FROM pledges WHERE project_id=? AND status='paid_confirmed' ORDER BY id DESC LIMIT 10", (p['id'],)).fetchall()
        messages = conn.execute("SELECT * FROM project_messages WHERE project_id=? AND status='visible' ORDER BY id DESC LIMIT 20", (p['id'],)).fetchall()
        names = _registered_names(conn)
    safe=lambda text: e(redact_public_text(text,names))
    goal=float(p['goal_amount'] or 0); total=float(p['pledged'] or 0); percent=min(100,int(total/goal*100)) if goal else 0
    asset_links=[f"<li><a href='/download?id={a['id']}'>Project file {i+1}</a><span>{a['size']//1024+1} KB</span></li>" for i,a in enumerate(assets)]
    media=[]
    for i,a in enumerate(assets):
        src=f"/download?id={a['id']}&amp;inline=1"
        if a['mime'] in ('image/jpeg','image/png','image/gif','image/webp'):
            media.append(f"<figure class='media-card'><img src='{src}' alt='Project image {i+1}'><figcaption>Project image {i+1}</figcaption></figure>")
        elif a['mime'] in ('video/mp4','video/webm'):
            media.append(f"<figure class='media-card'><video controls preload='metadata' src='{src}'></video><figcaption>Project video {i+1}</figcaption></figure>")
    gallery=f"<div class='media-gallery'>{''.join(media)}</div>" if media else "<p class='empty'>No photos or videos uploaded yet.</p>"
    message_items=''.join(f"<li><strong>Community member</strong><span>{e(m['created_at'][:10])}</span><p>{safe(m['message'])}</p></li>" for m in messages)
    rule_list="""<ol class='message-rules'><li>Do not share names, phone numbers, email addresses, social handles, links or other identifying details.</li><li>Do not request direct contact or off-platform payments.</li><li>Be respectful: no harassment or threats. Owner-added blocked phrases also apply.</li></ol><p class='muted'>Messages that trigger these checks are removed and the account is automatically blocked for owner review. Detection can miss disguised details or flag harmless text.</p>"""
    chat=f"""<section class='project-chat' id='project-chat'><h2>Ask the builder</h2><p class='muted'>Messages appear under a community alias.</p>{rule_list}<form method='post' action='/project/message' class='builder-form'><input type='hidden' name='csrf' value='{e(user['csrf'])}'><input type='hidden' name='project_id' value='{p['id']}'><label>Message<textarea required minlength='10' maxlength='1200' name='message' rows='4' placeholder='How will this project help students?'></textarea></label><button class='cta-primary' type='submit'>Send message</button></form><ul class='clean-list message-list'>{message_items or '<li>No questions yet.</li>'}</ul></section>"""
    payment_enabled=bool(owner_payment_url())
    funding=(f"""<form method='post' action='/pledge' class='pledge-form'><input type='hidden' name='csrf' value='{e(user['csrf'])}'><input type='hidden' name='project_id' value='{p['id']}'><label>Support amount (USD)<input required type='number' min='0.01' max='10000000' step='0.01' name='amount' value='25'></label><button class='cta-primary full' type='submit'>Continue to owner payment</button></form>""" if payment_enabled else "<p class='funding-unavailable'>Funding is unavailable until the owner configures a payment link.</p>")
    recent=''.join(f"<li><strong>{money(pl['amount'])}</strong> from a community supporter</li>" for pl in pledges)
    sale=f"<p class='sale-pill block'>Licence / sale price: {money(p['price'])}</p>" if float(p['price'] or 0)>0 else ''
    body=f"""<section class='project-detail'><div class='project-main'><span class='tag'>{safe(p['category'])}</span><h1>{safe(p['title'])}</h1><p class='provider'>Student project</p><p class='lead'>{safe(p['summary'])}</p><div class='rich-text'>{safe(p['details']).replace(chr(10),'<br>')}</div><h2>Project showcase</h2>{gallery}<h2>Project files</h2><ul class='clean-list asset-list'>{''.join(asset_links) if asset_links else '<li>No public release files yet.</li>'}</ul>{chat}</div><aside class='fund-card'><h2>Support this project</h2><div class='progress big'><span style='width:{percent}%'></span></div><p class='progress-copy'><strong>{money(total)}</strong> owner-confirmed of {money(goal)} goal</p>{sale}{funding}<p class='muted'>The payment link goes to the owner, not the creator. The owner separately decides whether and how to support the founder. Visiting the link is not proof of payment.</p><h3>Recent confirmed support</h3><ul class='clean-list pledge-list'>{recent or '<li>No owner-confirmed payments yet.</li>'}</ul></aside></section>"""
    return page_shell(redact_public_text(p['title'],names),body,user,'marketplace')


def is_admin(user):
    """Only the single allowlisted owner email may ever use admin features."""
    return bool(user and user["role"] == "admin"
                and user["email"].strip().lower() in ADMIN_EMAIL_ALLOWLIST
                and user["email"].strip().lower() == OWNER_ADMIN_EMAIL)

def infer_type(title: str) -> str:
    t = title.lower()
    # Explicit contest names take precedence, even when they offer a grant or scholarship.
    if re.search(r'\bhackathons?\b', t): return 'Hackathon'
    if COMPETITION_TITLE.search(t): return 'Competition'
    if "scholar" in t or "fellowship" in t: return "Scholarship"
    if "intern" in t or "trainee" in t: return "Internship"
    if "grant" in t or "fund" in t: return "Grant"
    if "challenge" in t: return "Competition"
    return "Opportunity"

def infer_deadline(text: str) -> str:
    clean = re.sub(r"(\d+)(st|nd|rd|th|md)\b", r"\1", text, flags=re.I)
    patterns = [
        r"(?:Application\s+)?Deadline:?\s*([A-Z][a-z]+\s+\d{1,2},\s*20\d{2})",
        r"(?:Application\s+)?Deadline:?\s*(\d{1,2}\s+[A-Z][a-z]+\s+20\d{2})",
        r"closes?\s+on\s+([A-Z][a-z]+\s+\d{1,2},\s*20\d{2})",
        r"by\s+([A-Z][a-z]+\s+\d{1,2},\s*20\d{2})",
    ]
    for pat in patterns:
        m = re.search(pat, clean, re.I)
        if m:
            raw = m.group(1).strip()
            for fmt in ("%B %d, %Y", "%d %B %Y"):
                try: return datetime.strptime(raw, fmt).date().isoformat()
                except ValueError: pass
    return "See official page"  # never invent a deadline

def strip_tags(text: str) -> str:
    text = re.sub(r"<[^>]+>", " ", text or "")
    text = re.sub(r"\s+", " ", html.unescape(text)).strip()
    return text[:700]

def sync_opportunities_from_feeds() -> tuple[int, str]:
    imported = 0; messages = []
    with db() as conn:
        for source in RSS_SOURCES:
            try:
                req = urllib.request.Request(source, headers={"User-Agent":"70ScholarBot/1.0"})
                data = urllib.request.urlopen(req, timeout=8).read()
                root = ET.fromstring(data)
                items = root.findall(".//item")[:12]
                source_count = 0
                for item in items:
                    title = (item.findtext("title") or "").strip()
                    link = (item.findtext("link") or source).strip()
                    desc = strip_tags(item.findtext("description") or item.findtext("{http://purl.org/rss/1.0/modules/content/}encoded") or "")
                    if not title: continue
                    typ = infer_type(title)
                    deadline = infer_deadline(title + " " + desc)
                    provider = urlparse(link).netloc.replace("www.", "") or "Auto source"
                    cur = conn.execute("""INSERT OR IGNORE INTO opportunities(type,title,provider,country,level,deadline,url,summary,tags,source,created_at)
                    VALUES(?,?,?,?,?,?,?,?,?,?,?)""", (typ,title,provider,"Global / verify","Students, youth, builders, or young professionals",deadline,link,desc or "Auto-imported opportunity. Verify eligibility and deadline on the source page.",typ.lower()+",auto-import",f"Auto RSS import from {source}",now_iso()))
                    if cur.rowcount: source_count += 1; imported += 1
                conn.execute("INSERT INTO sync_logs(source,imported,message,created_at) VALUES(?,?,?,?)", (source, source_count, "OK", now_iso()))
                messages.append(f"{source_count} from {source}")
            except Exception as ex:
                conn.execute("INSERT INTO sync_logs(source,imported,message,created_at) VALUES(?,?,?,?)", (source, 0, str(ex)[:300], now_iso()))
                messages.append(f"failed {source}: {ex}")
    return imported, "; ".join(messages)

def render_email_setup_panel(csrf: str) -> str:
    diag = email_setup_diagnostics()
    if diag['provider'] == 'brevo':
        provider = 'Brevo email API selected; delivery has not been verified.'
        sender = ('A sender address is configured. Verify it in Brevo; a Gmail sender may be rewritten.'
                  if diag['sender_mode'] == 'custom' else 'The Brevo sender is missing. Set BREVO_FROM in your hosting settings.')
    elif diag['provider'] == 'bird':
        provider = 'Bird email API selected; delivery has not been verified.'
        if diag['sender_mode'] == 'sandbox':
            sender = "Bird's onboarding sender is restricted to sandbox addresses and verified workspace members. Public registrations need a verified sending domain."
        elif diag['sender_mode'] == 'missing':
            sender = 'The Bird sender is missing. Configure a sender on a verified domain.'
        else:
            sender = 'A custom Bird sender is configured. Check that its domain is verified in Bird.'
    elif diag['provider'] == 'smtp':
        provider = 'SMTP selected; delivery has not been verified.'
        sender = ('A sender address is configured. Verify it with the email provider.' if diag['sender_mode'] == 'custom'
                  else 'The sender address is missing or local-only; configure a valid sender.')
    elif diag['provider'] == 'invalid':
        provider = 'The selected email provider is invalid; no email will be sent.'
        sender = 'Choose brevo, bird or smtp in the private hosting environment.'
    else:
        provider = 'No email provider configured.'
        sender = 'Set up a transactional email provider to send account emails.'
    warnings = []
    if diag['provider'] in ('brevo', 'bird', 'smtp') and not diag['configuration_ready']:
        warnings.append('The selected provider is incomplete. No other provider will be used as a fallback.')
    if not diag['public_https_link']:
        warnings.append('Account pages do not have a public HTTPS address. Set APP_BASE_URL to the site URL in your hosting settings.')
    if diag['render_smtp_restricted_port']:
        warnings.append('Render Free blocks SMTP ports 25, 465 and 587. Use an HTTPS email API or a supported alternative.')
    if diag['railway_smtp_restricted']:
        warnings.append('Railway Trial, Free and Hobby block direct SMTP. Use an HTTPS email API or verify your plan.')
    if diag['bird_region'] in ('invalid', 'mismatch'):
        warnings.append('The Bird region appears invalid or does not match the API key region.')
    if diag['provider'] == 'brevo':
        warnings.append('Brevo may track email opens and clicks. Account codes are in the message, not in tracked links. Enable anonymous email tracking in Brevo if available.')
    notes = ''.join(f"<li>{e(note)}</li>" for note in warnings)
    return f"""<div class='dash-panel wide' id='email-delivery'><h2>Account email delivery</h2>
      <p><strong>Provider:</strong> {e(provider)}</p><p><strong>Sender:</strong> {e(sender)}</p>
      {f"<ul>{notes}</ul>" if notes else ''}
      <p class='muted'>A provider accepting a request is not proof that it reached an inbox. Check spam and provider delivery events. Account verification uses email, not SMS.</p>
      <form method='post' action='/admin/email/test'><input type='hidden' name='csrf' value='{e(csrf)}'><button class='ghost-button' type='submit'>Send test email to the owner</button></form>
    </div>"""


def opportunity_revision(row) -> str:
    """Detect a concurrent edit without putting its free-text content in a URL."""
    content = json.dumps([row['deadline'], row['url'], row['summary']], ensure_ascii=False, separators=(',', ':'))
    return hashlib.sha256(content.encode('utf-8')).hexdigest()


def render_admin_opportunities(user, query, message='', kind='success'):
    q = (query.get('q', [''])[0] or '').strip()[:120]
    try: requested_page = int(query.get('page', ['1'])[0])
    except (ValueError, TypeError): requested_page = 1
    where, params = '1=1', []
    if q:
        where = '(LOWER(o.title) LIKE ? OR LOWER(o.provider) LIKE ? OR LOWER(o.country) LIKE ?)'
        params = [f'%{q.lower()}%'] * 3
    with db() as conn:
        count = conn.execute(f'SELECT COUNT(*) AS n FROM opportunities o WHERE {where}', params).fetchone()['n']
        pages = max(1, math.ceil(count / 20))
        page = max(1, min(requested_page, pages))
        rows = conn.execute(f"""SELECT o.*,c.checked_at AS review_checked_at,c.availability AS review_availability,
            c.deadline_snapshot AS review_deadline_snapshot,c.url_snapshot AS review_url_snapshot
            FROM opportunities o LEFT JOIN opportunity_checks c ON c.opportunity_id=o.id
            WHERE {where} ORDER BY o.title ASC,o.id ASC LIMIT 20 OFFSET ?""", params + [(page - 1) * 20]).fetchall()
    cards = []
    for item in rows:
        _, status = current_listing_review(item)
        options = ''.join(f'<option value="{value}" {"selected" if value == status else ""}>{label}</option>'
                          for value, label in (('unknown','Unconfirmed'), ('open','Open when checked'), ('closed','Closed when checked')))
        cards.append(f'''<article class="tracker-item admin-check-card"><h3>{e(item['title'])}</h3><p>{e(item['provider'])} · {e(item['country'])} · {e(item['type'])}</p><p class="listing-review">{e(listing_review_note(item))}</p><p><a href="{e(anchor_url(item['url']))}" target="_blank" rel="noopener noreferrer">Open current source ↗</a></p><form method="post" action="/admin/opportunity/check" class="builder-form"><input type="hidden" name="csrf" value="{e(user['csrf'])}"><input type="hidden" name="opportunity_id" value="{item['id']}"><input type="hidden" name="revision" value="{opportunity_revision(item)}"><input type="hidden" name="return_q" value="{e(q)}"><input type="hidden" name="return_page" value="{page}"><div class="form-row"><label>Listed deadline<input name="deadline" value="{e(item['deadline'])}" maxlength="80" required><span class="form-hint">Use YYYY-MM-DD when one exact date is known; otherwise describe the uncertainty.</span></label><label>Application status at this check<select name="availability">{options}</select></label></div><label>Official organiser page<input type="url" name="url" value="{e(item['url'])}" maxlength="2000" required></label><label>Listing summary<textarea name="summary" rows="4" maxlength="4000" required>{e(item['summary'])}</textarea><span class="form-hint">Correct or remove old claims if the current source no longer supports them.</span></label><label class="admin-review-note"><input type="checkbox" name="confirmed" value="1" required> I checked the current official organiser page, this deadline and status now.</label><button class="cta-primary slim" type="submit">Save checked listing</button></form></article>''')
    def page_link(n, label):
        return f'<a class="ghost-button slim" href="/admin/opportunities?{e(urlencode({"q":q,"page":n}))}">{label}</a>'
    pagination = (page_link(page-1, '← Previous') if page > 1 else '') + f' <span>Page {page} of {pages} · {count} listings</span> ' + (page_link(page+1, 'Next →') if page < pages else '')
    body = f'''<section class="page-hero compact"><p class="eyebrow">Owner review</p><h1>Check dates and official sources.</h1><p>Record a check only after opening the organiser's current page. Old listings have no invented check date.</p></section><section class="panel-section admin-checks">{flash(message, kind) if message else ''}<p>Update the deadline, source and summary to match the official page. If dates or status are uncertain, say so and choose Unconfirmed. A status records what you saw at that time; it can change.</p><form class="filter-bar" method="get" action="/admin/opportunities"><label>Find a listing<input type="search" name="q" maxlength="120" value="{e(q)}" placeholder="Title, provider or country"></label><button class="cta-primary slim" type="submit">Search</button><a class="ghost-button slim" href="/admin/opportunities">Clear</a></form><p>{pagination}</p><div class="admin-check-list">{''.join(cards) if cards else '<p class="empty">No listings match this search.</p>'}</div><p>{pagination}</p><a href="/admin#content">← Back to admin</a></section>'''
    return page_shell('Review opportunity dates', body, user, 'admin')


def render_admin(user, msg='', query=None, msg_kind='success'):
    query = query or {}
    if not msg:
        msg = {'added': 'Photo added to the homepage slideshow.',
               'removed': 'Photo removed from the homepage slideshow.'}.get(query.get('slide_result', [''])[0], '')
        if not msg:
            msg = {'added': 'Student story published.', 'removed': 'Student story removed from the website.'}.get(query.get('story_result', [''])[0], '')
    try: requested_user_page=int(query.get('users_page',['1'])[0])
    except (ValueError, TypeError): requested_user_page=1
    cutoff=(datetime.now(timezone.utc)-timedelta(days=7)).isoformat(timespec='seconds')
    with db() as conn:
        def count(sql, params=()): return conn.execute(sql,params).fetchone()['n']
        stats={
          'Total users':count("SELECT COUNT(*) n FROM users WHERE email<>'demo@70scholar.local'"),
          'Active (7 days)':count("SELECT COUNT(*) n FROM users WHERE email<>'demo@70scholar.local' AND banned=0 AND (email_verified=1 OR admin_approved=1 OR EXISTS (SELECT 1 FROM google_identities gi WHERE gi.user_id=users.id AND gi.origin='google_signup')) AND last_active>=?",(cutoff,)),
          'Unverified emails':count("SELECT COUNT(*) n FROM users WHERE email<>'demo@70scholar.local' AND email_verified=0"),
          'Awaiting access':count("SELECT COUNT(*) n FROM users WHERE email<>'demo@70scholar.local' AND email_verified=0 AND admin_approved=0 AND banned=0 AND NOT EXISTS (SELECT 1 FROM google_identities gi WHERE gi.user_id=users.id AND gi.origin='google_signup')"),
          'Blocked accounts':count("SELECT COUNT(*) n FROM users WHERE email<>'demo@70scholar.local' AND banned=1"),
          'Pending projects':count("SELECT COUNT(*) n FROM projects WHERE status='pending_review'"),
          'Open message flags':count("SELECT COUNT(*) n FROM message_incidents WHERE status='open'"),
        }
        total_user_rows=count('SELECT COUNT(*) n FROM users')
        user_pages=max(1,math.ceil(total_user_rows/50))
        user_page=max(1,min(requested_user_page,user_pages))
        users=conn.execute('''SELECT u.*, CASE WHEN EXISTS (SELECT 1 FROM google_identities gi
            WHERE gi.user_id=u.id AND gi.origin='google_signup') THEN 1 ELSE 0 END AS google_signup
            FROM users u ORDER BY u.id DESC LIMIT 50 OFFSET ?''',((user_page-1)*50,)).fetchall()
        pending_projects=conn.execute("SELECT p.*,u.name maker_name,u.email maker_email FROM projects p JOIN users u ON u.id=p.user_id WHERE p.status='pending_review' ORDER BY p.updated_at DESC").fetchall()
        pending_assets={p['id']:conn.execute('SELECT id,filename,mime,size FROM assets WHERE project_id=? ORDER BY id DESC',(p['id'],)).fetchall() for p in pending_projects}
        projects=conn.execute('SELECT p.*,u.name maker_name FROM projects p JOIN users u ON u.id=p.user_id ORDER BY p.updated_at DESC LIMIT 250').fetchall()
        payout_projects=conn.execute("SELECT p.id,p.title FROM projects p WHERE EXISTS (SELECT 1 FROM pledges pl WHERE pl.project_id=p.id AND pl.status='paid_confirmed') ORDER BY p.title,p.id").fetchall()
        opps=conn.execute('SELECT * FROM opportunities ORDER BY created_at DESC LIMIT 12').fetchall()
        stories=conn.execute('SELECT id,story,created_at FROM success_stories ORDER BY created_at DESC,id DESC').fetchall()
        logs=conn.execute('SELECT * FROM sync_logs ORDER BY id DESC LIMIT 5').fetchall()
        submissions=conn.execute("SELECT s.*,u.name submitter,u.email submitter_email FROM opportunity_submissions s JOIN users u ON u.id=s.user_id WHERE s.status='pending' ORDER BY s.id DESC LIMIT 30").fetchall()
        sources=conn.execute('SELECT * FROM feed_sources ORDER BY id').fetchall()
        slideshow_photos=conn.execute('SELECT id,bundled_path,caption,position FROM slideshow_photos ORDER BY position,id').fetchall()
        payments=conn.execute("""SELECT pl.*,p.title,py.reference FROM pledges pl JOIN projects p ON p.id=pl.project_id
            JOIN payments py ON py.id=(SELECT MAX(id) FROM payments px WHERE px.pledge_id=pl.id AND px.provider='owner_link') ORDER BY CASE WHEN pl.status='payment_pending' THEN 0 ELSE 1 END, pl.id DESC LIMIT 100""").fetchall()
        disbursements=conn.execute('SELECT d.*,p.title FROM disbursements d JOIN projects p ON p.id=d.project_id ORDER BY d.id DESC LIMIT 30').fetchall()
        incidents=conn.execute("SELECT i.*,u.name,u.email,p.title FROM message_incidents i LEFT JOIN users u ON u.id=i.user_id LEFT JOIN projects p ON p.id=i.project_id WHERE i.status='open' ORDER BY i.id DESC LIMIT 100").fetchall()
        legacy=conn.execute("SELECT m.*,p.title FROM project_messages m JOIN projects p ON p.id=m.project_id WHERE m.status='legacy_review' ORDER BY m.id DESC LIMIT 100").fetchall()
    csrf=e(user['csrf'])
    cards=''.join(f"<div class='stat-card'><span>{e(k)}</span><strong>{v}</strong></div>" for k,v in stats.items())
    slide_cards=''
    for photo in slideshow_photos:
        caption=photo['caption'].strip()
        label=caption or 'Untitled slideshow photo'
        source='Website photo' if photo['bundled_path'] else 'Uploaded photo'
        slide_cards+=f"""<article class='admin-slide-card'><img src='{e(slide_image_url(photo))}' alt='{e(label)}' loading='lazy'><div class='admin-slide-info'><strong>{e(label)}</strong><span>{source}</span></div><form method='post' action='/admin/slideshow/remove' onsubmit="return confirm('Remove this photo from the homepage slideshow?');"><input type='hidden' name='csrf' value='{csrf}'><input type='hidden' name='photo_id' value='{photo['id']}'><button class='ghost-button danger' type='submit'>Remove photo</button></form></article>"""
    user_pagination = (f"<a class='ghost-button slim' href='/admin?users_page={user_page-1}#people'>← Previous</a>" if user_page>1 else '') + f" <span>Page {user_page} of {user_pages}</span> " + (f"<a class='ghost-button slim' href='/admin?users_page={user_page+1}#people'>Next →</a>" if user_page<user_pages else '')
    user_rows=''
    for u in users:
        protected=u['email'].lower()==OWNER_ADMIN_EMAIL
        access=('Blocked' if u['banned'] else 'Manual grant' if u['admin_approved'] else 'Verified email' if u['email_verified'] else 'Google sign-in' if u['google_signup'] else 'Awaiting access')
        role_options=''.join(f"<option value='{r}' {'selected' if u['role']==r else ''}>{r}</option>" for r in ('student','maker','moderator'))
        role_form=(f"<form method='post' action='/admin/user/role' class='table-form'><input type='hidden' name='csrf' value='{csrf}'><input type='hidden' name='user_id' value='{u['id']}'><select name='role'>{role_options}</select><button class='ghost-button'>Save role</button></form>" if not protected else 'Owner admin')
        buttons=(f"<button name='action' value='grant' class='ghost-button'>Grant access</button><button name='action' value='revoke' class='ghost-button'>Revoke grant</button><button name='action' value='{'unban' if u['banned'] else 'ban'}' class='ghost-button'>{'Unblock' if u['banned'] else 'Block'}</button><button name='action' value='reset' class='ghost-button'>Reset password</button><button name='action' value='delete' class='ghost-button danger'>Delete</button>" if not protected else '')
        actions=f"<form method='post' action='/admin/user/action' class='table-form'><input type='hidden' name='csrf' value='{csrf}'><input type='hidden' name='user_id' value='{u['id']}'>{buttons}</form>"
        user_rows+=f"<tr id='user-{u['id']}'><td>{u['id']}</td><td><a href='/admin/user?id={u['id']}'>{e(u['name'])}</a></td><td>{e(u['email'])}<br>{e(u['phone'] or 'No phone on older account')}</td><td>{'Verified' if u['email_verified'] else 'Unverified'}</td><td>{access}<br><small>{e(u['ban_reason'])}</small></td><td>{e((u['last_active'] or '')[:10] or 'Never')}</td><td>{role_form}</td><td>{actions}</td></tr>"
    pending_rows=''
    for p in pending_projects:
        files=pending_assets[p['id']]
        file_html=''.join(f"<li><a href='/download?id={a['id']}'>Review {e(a['filename'])}</a> · {e(a['mime'])} · {a['size']//1024+1} KB</li>" for a in files)
        pending_rows+=f"""<article class='mini-card moderation-card'><span class='tag'>Pending review</span><h3>{e(p['title'])}</h3><p class='provider'>Private owner record: {e(p['maker_name'])} · {e(p['maker_email'])}</p><p><strong>Category:</strong> {e(p['category'])} · <strong>Goal:</strong> {money(p['goal_amount'])} · <strong>Price:</strong> {money(p['price'])}</p><p><strong>Summary:</strong> {e(p['summary'])}</p><details><summary>Review complete description and all files</summary><p class='admin-project-detail'>{e(p['details']).replace(chr(10),'<br>')}</p><p class='muted'>Older links (not published): {e(p['demo_url'])} {e(p['repo_url'])}</p><ul class='clean-list'>{file_html or '<li>No files uploaded.</li>'}</ul></details><form method='post' action='/admin/project/action' class='builder-form'><input type='hidden' name='csrf' value='{csrf}'><input type='hidden' name='project_id' value='{p['id']}'><input type='hidden' name='review_version' value='{p['review_version']}'><label class='admin-review-note'><input type='checkbox' name='confirmed' value='1'> I reviewed the complete text and every file for personal information and safety.</label><div class='card-actions'><button name='action' value='approve' class='cta-primary slim'>Approve &amp; publish</button><button name='action' value='reject' class='ghost-button'>Reject</button></div></form></article>"""
    project_rows=''.join(f"<tr><td>{p['id']}</td><td>{e(p['title'])}</td><td>{e(p['maker_name'])}</td><td>{e(p['status'].replace('_',' ').title())}</td><td>{e(p['updated_at'][:10])}</td><td><form method='post' action='/admin/project/action' class='table-form'><input type='hidden' name='csrf' value='{csrf}'><input type='hidden' name='project_id' value='{p['id']}'><button name='action' value='draft' class='ghost-button'>Make draft</button><button name='action' value='reject' class='ghost-button'>Reject</button><button name='action' value='delete' class='ghost-button danger'>Delete</button></form></td></tr>" for p in projects)
    opp_rows=''.join(f"<tr><td>{e(o['type'])}</td><td>{e(o['title'])}</td><td>{e(o['deadline'])}</td><td><a href='{e(anchor_url(o['url']))}' target='_blank' rel='noopener noreferrer'>Source ↗</a></td><td><form method='post' action='/admin/opportunity/delete'><input type='hidden' name='csrf' value='{csrf}'><input type='hidden' name='opportunity_id' value='{o['id']}'><button class='ghost-button'>Delete</button></form></td></tr>" for o in opps)
    story_rows=''.join(f"<article class='mini-card'><p>{e(s['story']).replace(chr(10),'<br>')}</p><p class='muted'>Added {e(s['created_at'][:10])} · owner attested permission and verification</p><form method='post' action='/admin/story/delete'><input type='hidden' name='csrf' value='{csrf}'><input type='hidden' name='story_id' value='{e(s['id'])}'><button class='ghost-button danger' type='submit'>Remove story</button></form></article>" for s in stories)
    log_rows=''.join(f"<li><strong>{e(l['imported'])}</strong> imported from {e(l['source'])}<br><span>{e(l['message'])}</span></li>" for l in logs)
    source_rows=''.join(f"<li><span>{e(r['url'])}</span><form method='post' action='/admin/source/fetch' class='table-form'><input type='hidden' name='csrf' value='{csrf}'><input type='hidden' name='url' value='{e(r['url'])}'><button class='ghost-button'>Fetch now</button></form><form method='post' action='/admin/source/delete' class='table-form'><input type='hidden' name='csrf' value='{csrf}'><input type='hidden' name='source_id' value='{r['id']}'><button class='ghost-button danger'>Remove</button></form></li>" for r in sources)
    def submission_card(r):
        preview=f"<img class='link-preview-image' src='/admin/submission/preview?id={r['id']}' alt='Preview from submitted link' loading='lazy'>" if r['fetched_image'] else ''
        fetched=f"<div class='fetched-box'><strong>What we found on the page</strong><p>{e(r['fetched_summary'])}</p></div>" if r['fetched_summary'] else ''
        edit=f"""<div class='admin-edit-grid'><label>Title<input name='title' value='{e(r['title'])}' maxlength='200'></label><label>Provider<input name='provider' value='{e(r['provider'])}' maxlength='160'></label><label>Deadline<input name='deadline' value='{e(r['deadline'])}' maxlength='80'></label></div><label class='admin-summary-label'>Published summary<textarea name='summary' rows='3' maxlength='1200'>{e(r['summary'])}</textarea></label>""" if r['source_mode']=='link' else ''
        choices = list(LISTING_TYPES)
        if r['type'] not in choices: choices.append(r['type'])
        type_options = ''.join(f"<option value='{e(t)}' {'selected' if r['type']==t else ''}>{e(t)}</option>" for t in choices)
        type_field = f"<label>Listing type<select name='type'>{type_options}</select></label>"
        return f"""<article class='mini-card moderation-card submission-card'>{preview}<span class='tag'>{e(r['type'])} · {'Link preview' if r['source_mode']=='link' else 'Manual entry'}</span><h3>{e(r['title'])}</h3><p>{e(r['summary'])}</p>{fetched}<p class='provider'>{e(r['submitter'])} · {e(r['submitter_email'])} · {e(r['deadline'])}</p><p><a href='{e(anchor_url(r['url']))}' target='_blank' rel='noopener noreferrer'>Open original link ↗</a></p><form method='post' action='/admin/submission/action' class='card-actions'><input type='hidden' name='csrf' value='{csrf}'><input type='hidden' name='submission_id' value='{r['id']}'>{type_field}{edit}<div class='card-actions'><label class='admin-review-note'><input type='checkbox' name='confirmed' value='1'> I checked the current official organiser page and deadline</label><button name='action' value='approve' class='cta-primary slim'>Approve &amp; publish</button><button name='action' value='reject' class='ghost-button'>Reject</button></div></form></article>"""
    sub_rows=''.join(submission_card(r) for r in submissions)
    incident_rows=''.join(f"""<article class='mini-card'><span class='tag'>Flagged · {e(i['reason'])}</span><p><strong>{e(i['name'] or 'Deleted account')}</strong> · {e(i['email'] or '')} · {e(i['title'] or 'Project removed')}</p><p class='admin-private-text'>{e(i['raw_text'])}</p><form method='post' action='/admin/message/review'><input type='hidden' name='csrf' value='{csrf}'><input type='hidden' name='kind' value='incident'><input type='hidden' name='record_id' value='{i['id']}'><button name='action' value='reviewed' class='ghost-button'>Mark reviewed</button></form></article>""" for i in incidents)
    legacy_rows=''.join(f"""<article class='mini-card'><span class='tag'>Older message · not published</span><p><strong>{e(m['name'])}</strong> · {e(m['email'])} · {e(m['title'])}</p><p class='admin-private-text'>{e(m['message'])}</p><form method='post' action='/admin/message/review' class='table-form'><input type='hidden' name='csrf' value='{csrf}'><input type='hidden' name='kind' value='legacy'><input type='hidden' name='record_id' value='{m['id']}'><button name='action' value='approve' class='ghost-button'>Publish if safe</button><button name='action' value='delete' class='ghost-button danger'>Delete</button></form></article>""" for m in legacy)
    payment_rows=''
    for pl in payments:
        actions=''
        if pl['status']=='payment_pending':
            actions=f"""<form method='post' action='/admin/payment/action' class='builder-form'><input type='hidden' name='csrf' value='{csrf}'><input type='hidden' name='pledge_id' value='{pl['id']}'><label class='admin-review-note'><input type='checkbox' name='confirmed' value='1'> I checked the provider record and verified this payment.</label><div class='card-actions'><button name='action' value='confirm' class='ghost-button'>Mark confirmed</button><button name='action' value='cancel' class='ghost-button danger'>Cancel request</button></div></form>"""
        payment_rows+=f"<li><strong>{money(pl['amount'])}</strong> · {e(pl['title'])}<br><span>{e(pl['reference'])} · {e(pl['status'].replace('_',' '))} · {e(pl['name'])} ({e(pl['email'])})</span>{actions}</li>"
    disbursement_rows=''.join(f"<li><strong>{money(d['amount'])}</strong> · {e(d['title'])} · {e(d['reference'])}<br><span>{e(d['note'])} · {e(d['created_at'][:10])}</span></li>" for d in disbursements)
    project_options=''.join(f"<option value='{p['id']}'>{e(p['title'])} · #{p['id']}</option>" for p in payout_projects)
    auto_on=get_setting('auto_sync','0')=='1'
    owner_link=get_setting('owner_payment_link','')
    blocked_phrases=get_setting('message_blocked_phrases','')
    storage_note = ('Accounts use the database and new uploads use a private storage bucket. Keep independent backups; free plans have size and inactivity limits.' if CLOUD_STORAGE else ('Photos and account data use the configured database. Keep independent backups; free storage has size and inactivity limits.' if DATABASE_URL else 'Without a persistent disk, a Render deploy or restart can erase slideshow changes and other data. Keep backups.'))
    body=f"""<section class='page-hero compact admin-hero'><p class='eyebrow'>Admin command center</p><h1>Manage reviews, people and funding.</h1><p>Owner-only tools for {e(OWNER_ADMIN_EMAIL)}. Personal records below are private.</p></section>
    <section class='admin-shell'><aside class='admin-sidebar'><p class='eyebrow eyebrow-dark'>Workspace</p><h2>Admin menu</h2><nav class='admin-nav' aria-label='Admin sections'><a href='#review'>① Review queue</a><a href='#content'>② Content</a><a href='#slideshow-settings' class='admin-nav-child'>↳ Slideshow photos</a><a href='/admin/opportunities' class='admin-nav-child'>↳ Check listing dates</a><a href='#student-stories-admin' class='admin-nav-child'>↳ Student stories</a><a href='#automation'>③ Automation</a><a href='#people'>④ People</a><a href='#email-delivery' class='admin-nav-child'>↳ Account email</a><a href='#safety'>⑤ Message safety</a><a href='#funding'>⑥ Funding</a></nav><p class='admin-sidebar-note'>Review project text, files and opportunity links before publication.</p></aside><div class='admin-main'><div class='stats-row'>{cards}</div>{flash(msg,msg_kind) if msg else ''}
    <h2 class='admin-group-title' id='review'>1 · Review queue</h2><div class='dash-panel wide' id='submissions'><h2>Community submissions</h2><p class='muted'>Submissions stay private until approved. Verify the original page and deadlines.</p><div class='mini-grid'>{sub_rows or '<p class="empty">No submissions waiting for review.</p>'}</div></div>
    <div class='dash-panel wide'><h2>Project moderation queue</h2><p class='muted'>Open every project, read its full text and inspect each attachment for identifying information. Automatic filters cannot inspect file contents. Reject material you cannot approve safely.</p><div class='mini-grid'>{pending_rows or '<p class="empty">No projects waiting for review.</p>'}</div></div>
    <h2 class='admin-group-title' id='content'>2 · Content &amp; catalogue</h2>
    <div class='dash-panel wide slideshow-admin' id='slideshow-settings'><div class='slide-admin-heading'><div><p class='eyebrow eyebrow-dark'>Homepage</p><h2>Slideshow photos</h2><p class='muted'>Add a new photo or remove any existing photo below. New photos appear first.</p></div><span class='slide-admin-count'>{len(slideshow_photos)} / {MAX_SLIDES} photos</span></div>
    {flash(msg,msg_kind) if msg and query.get('slide_result') else ''}
    <p class='slide-admin-warning'><strong>Storage:</strong> {e(storage_note)} Only publish photos when you have permission and any required consent, especially for minors. Removing a photo cannot recall copies already shared.</p>
    <form method='post' action='/admin/slideshow/add' enctype='multipart/form-data' class='builder-form slide-upload-form'><input type='hidden' name='csrf' value='{csrf}'><label>Choose a photo<input type='file' name='photo' accept='image/jpeg,image/png,image/webp' required><span class='form-hint'>JPEG, PNG or WebP · maximum 8 MB · metadata is removed.</span></label><label>Photo description <span class='optional'>(optional)</span><input type='text' name='caption' maxlength='160' placeholder='Describe this photo'><span class='form-hint'>Shown on the photo and used for accessibility.</span></label><button class='cta-primary slim' type='submit'>Add photo to slideshow</button></form>
    <div class='admin-slide-grid'>{slide_cards or '<p class="empty">No slideshow photos yet. Add one above to show the slideshow.</p>'}</div></div>
    <div class='dash-panel admin-form' id='add-opportunity'><h2>Add a listing manually</h2><p class='muted'>Choose Competition or Hackathon to place a contest in the Competitions section. After posting, use Check listing dates to record an actual review.</p><form method='post' action='/admin/opportunity/add' class='builder-form'><input type='hidden' name='csrf' value='{csrf}'><div class='form-row'><label>Type<select name='type'><option>Scholarship</option><option>Internship</option><option>Competition</option><option>Grant</option><option>Hackathon</option><option>Opportunity</option></select></label><label>Deadline<input required name='deadline' placeholder='YYYY-MM-DD or See official page'></label></div><label>Title<input required name='title'></label><div class='form-row'><label>Provider<input required name='provider'></label><label>Country / region<input required name='country' value='Global'></label></div><label>Level<input required name='level' value='Students'></label><label>Application URL<input required type='url' name='url'></label><label>Summary<textarea required name='summary' rows='4'></textarea></label><label>Tags<input name='tags'></label><button class='cta-primary'>Post opportunity</button></form></div>
    <div class='dash-panel'><h2>Newest opportunities</h2><p class='muted'>Last-checked dates appear only after you review a listing's current official page.</p><p><a href='/admin/opportunities'>Review and update all listing dates and sources →</a></p><div class='table-wrap'><table><thead><tr><th>Type</th><th>Title</th><th>Deadline</th><th>Link</th><th>Action</th></tr></thead><tbody>{opp_rows}</tbody></table></div></div>
    <div class='dash-panel wide' id='student-stories-admin'><h2>Student stories</h2><p class='muted'>Only share a genuine story after checking it and obtaining the person's permission, plus any required parent or guardian permission for a minor. Do not include names, contact details or other identifying information. Automated checks cannot catch everything. Stories appear publicly on the homepage and trust page.</p><form method='post' action='/admin/story/add' class='builder-form'><input type='hidden' name='csrf' value='{csrf}'><label>Anonymous story<textarea name='story' rows='4' minlength='20' maxlength='600' required placeholder='Write a short, verified experience without names or contact details.'></textarea></label><label class='admin-review-note'><input type='checkbox' name='verified' value='1' required> I checked that this story is genuine and accurate.</label><label class='admin-review-note'><input type='checkbox' name='consent' value='1' required> I have permission to publish it, including any required guardian permission.</label><button class='cta-primary slim' type='submit'>Publish anonymous story</button></form><div class='mini-grid'>{story_rows or '<p class="empty">No student stories have been published.</p>'}</div></div>
    <h2 class='admin-group-title' id='automation'>3 · Automation &amp; imports</h2><div class='dash-panel'><h2>Automatic opportunity posting</h2><p class='muted'>Imports from saved sources; verify deadlines. Auto-import is {'ON' if auto_on else 'OFF'}.</p><form method='post' action='/admin/auto-sync' class='table-form'><input type='hidden' name='csrf' value='{csrf}'><input type='hidden' name='enabled' value='{'0' if auto_on else '1'}'><button class='ghost-button'>Turn {'off' if auto_on else 'on'} auto-import</button></form><form method='post' action='/admin/sync' class='table-form'><input type='hidden' name='csrf' value='{csrf}'><button class='cta-primary slim'>Sync now</button></form><ul class='clean-list'>{log_rows or '<li>No syncs yet.</li>'}</ul></div>
    <div class='dash-panel'><h2>Auto-import &amp; source links</h2><form method='post' action='/admin/source/add' class='builder-form'><input type='hidden' name='csrf' value='{csrf}'><label>Add a feed or webpage link<input name='url' type='url' placeholder='https://example.com/feed' required></label><button class='cta-primary slim'>Save link</button></form><form method='post' action='/admin/source/fetch' class='builder-form'><input type='hidden' name='csrf' value='{csrf}'><label>Fetch a one-off link<input name='url' type='url' required></label><button class='ghost-button'>Fetch now</button></form><ul class='clean-list admin-source-list'>{source_rows or '<li>No saved sources.</li>'}</ul></div>
    <h2 class='admin-group-title' id='people'>4 · People &amp; records</h2><div class='dash-panel wide'><h2>User controls</h2><p class='muted'>Active = signed-in activity in the last 7 days. Email verification and a manual access grant are separate.</p><p><a href='/admin/users'>Open the separate Users section →</a></p><div class='user-pagination'>{user_pagination}</div><div class='table-wrap'><table><thead><tr><th>ID</th><th>Name</th><th>Private email / phone</th><th>Email proof</th><th>Access</th><th>Last active</th><th>Role</th><th>Actions</th></tr></thead><tbody>{user_rows}</tbody></table></div></div>
    {render_email_setup_panel(user['csrf'])}
    <div class='dash-panel wide'><h2>Google sign-in</h2><p class='muted'>{('Enabled for listed test emails only.' if google_test_allowlist() else 'Enabled for visitors.') + ' A real Google sign-in must be tested.' if google_signin_ready() else 'Off or incomplete. Follow the Google setup guide and keep credentials private in Render.'}</p><p class='muted'>Google redirect URI: <code class='wrap-code'>{e(google_redirect_uri())}</code></p><p class='muted'>Google sign-in does not configure account emails. Existing users connect Google from their own Account settings.</p></div>
    <div class='dash-panel wide'><h2>Recent projects</h2><div class='table-wrap'><table><thead><tr><th>ID</th><th>Title</th><th>Owner</th><th>Status</th><th>Updated</th><th>Actions</th></tr></thead><tbody>{project_rows}</tbody></table></div></div>
    <h2 class='admin-group-title' id='safety'>5 · Message safety</h2><div class='dash-panel wide'><h2>Message rules and detection</h2><p>Built-in checks prohibit contact details, names, off-platform payments, threats and harassment. Violations are suppressed and accounts automatically blocked; the owner account is exempt from blocking. Filters may miss disguised information or flag innocent wording. Review before unblocking.</p><form method='post' action='/admin/message/settings' class='builder-form'><input type='hidden' name='csrf' value='{csrf}'><label>Extra blocked phrases · one per line<textarea name='blocked_phrases' rows='4' maxlength='8000'>{e(blocked_phrases)}</textarea></label><button class='cta-primary slim'>Save phrases</button></form></div>
    <div class='dash-panel wide'><h2>Flagged messages · owner only</h2><p class='muted'>Raw flagged text is visible only here. Mark reviewed, then use User controls to unblock if appropriate.</p><div class='mini-grid'>{incident_rows or '<p class="empty">No open flags.</p>'}</div></div>
    <div class='dash-panel wide'><h2>Older messages awaiting review</h2><p class='muted'>Older messages were hidden during the privacy update. Publish only if safe; identifying fields are never shown to other users.</p><div class='mini-grid'>{legacy_rows or '<p class="empty">No older messages awaiting review.</p>'}</div></div>
    <h2 class='admin-group-title' id='funding'>6 · Funding &amp; disbursement records</h2><div class='dash-panel wide'><h2>Owner payment link</h2><p class='muted'>Use an HTTPS checkout link belonging to you. Leave blank to disable funding. 70Scholar cannot determine who owns a checkout link.</p><form method='post' action='/admin/payment/settings' class='builder-form'><input type='hidden' name='csrf' value='{csrf}'><label>Owner HTTPS payment link<input type='url' name='owner_payment_link' value='{e(owner_link)}' placeholder='https://your-payment-provider.example/checkout'></label><button class='cta-primary slim'>Save owner link</button></form></div>
    <div class='dash-panel wide'><h2>Payment requests</h2><p class='muted'>A visit to checkout is not proof of payment. Confirm only after checking your actual provider account. Amounts appear publicly only after your manual confirmation.</p><ul class='clean-list'>{payment_rows or '<li>No owner-link payment requests yet.</li>'}</ul></div>
    <div class='dash-panel wide'><h2>Record an external disbursement</h2><p class='muted'>This is a record only. Send money separately outside 70Scholar. A record cannot exceed the remaining owner-confirmed support for that project.</p><form method='post' action='/admin/disbursement' class='builder-form'><input type='hidden' name='csrf' value='{csrf}'><label>Project<select name='project_id' required><option value=''>Choose a project</option>{project_options}</select></label><div class='form-row'><label>Amount (USD)<input name='amount' type='number' min='0.01' step='0.01' required></label><label>External transfer reference<input name='reference' required maxlength='160'></label></div><label>Private note<input name='note' maxlength='400'></label><label class='admin-review-note'><input type='checkbox' name='confirmed' value='1' required> The transfer has already been made outside 70Scholar.</label><button class='cta-primary slim'>Record disbursement</button></form><ul class='clean-list'>{disbursement_rows or '<li>No external transfers recorded.</li>'}</ul></div>
    </div></section>"""
    return page_shell('Admin',body,user,'admin')


def owner_user_avatar(item):
    """Render only a local, access-controlled profile photo, never an external URL."""
    photo = item['profile_photo_url'] or ''
    allowed = rf"/uploads/profiles/user-{item['id']}-[a-f0-9]+\.(?:jpg|jpeg|png|gif|webp)"
    if re.fullmatch(allowed, photo, re.I):
        return f"<img src='{e(photo)}' alt='' loading='lazy'>"
    initials = ''.join(part[0].upper() for part in (item['name'] or '').split()[:2]) or 'U'
    return f'<span aria-hidden="true">{e(initials)}</span>'


def owner_user_access(item):
    if item['banned']: return 'Blocked'
    if item['admin_approved']: return 'Owner access grant'
    if item['email_verified']: return 'Email verified'
    if 'google_signup' in item.keys() and item['google_signup']: return 'Google sign-in'
    return 'Awaiting access'


def render_owner_users(owner, query):
    """A separate paginated directory. The caller must enforce owner access."""
    try: requested = int(query.get('page', ['1'])[0])
    except (TypeError, ValueError): requested = 1
    with db() as conn:
        total = conn.execute('SELECT COUNT(*) n FROM users').fetchone()['n']
        pages = max(1, math.ceil(total / 24))
        page = max(1, min(requested, pages))
        rows = conn.execute('''SELECT u.id,u.name,u.email,u.phone,u.role,u.banned,u.email_verified,u.admin_approved,
            u.last_active,u.profile_photo_url, CASE WHEN EXISTS
            (SELECT 1 FROM google_identities gi WHERE gi.user_id=u.id AND gi.origin='google_signup') THEN 1 ELSE 0 END AS google_signup
            FROM users u ORDER BY u.id DESC LIMIT 24 OFFSET ?''', ((page-1)*24,)).fetchall()
    cards = []
    for item in rows:
        cards.append(f'''<article class='owner-user-card'><div class='owner-user-avatar'>{owner_user_avatar(item)}</div>
          <div class='owner-user-summary'><h2><a href='/admin/user?id={item['id']}'>{e(item['name'])}</a></h2>
          <p>{e(item['email'])}</p><p class='muted'>{e(owner_user_access(item))} · {e(item['role'].title())}</p>
          <a href='/admin/user?id={item['id']}'>View private profile →</a></div></article>''')
    previous = f"<a class='ghost-button slim' href='/admin/users?page={page-1}'>← Previous</a>" if page > 1 else ''
    following = f"<a class='ghost-button slim' href='/admin/users?page={page+1}'>Next →</a>" if page < pages else ''
    body = f'''<section class='page-hero compact'><p class='eyebrow'>Owner only</p><h1>Users.</h1>
      <p>View each account and profile privately. Other members cannot see this directory.</p></section>
      <section class='panel-section owner-users'><p>{total} account{'s' if total != 1 else ''} · <a href='/admin#people'>Manage user access in Admin →</a></p>
      <div class='owner-user-grid'>{''.join(cards) if cards else '<p class="empty">No user accounts yet.</p>'}</div>
      <nav class='user-pagination' aria-label='Users pagination'>{previous}<span>Page {page} of {pages}</span>{following}</nav></section>'''
    return page_shell('Users', body, owner, 'users')


def render_owner_user_profile(owner, user_id):
    """Show existing profile fields to the owner only; never select secrets."""
    if not re.fullmatch(r'[0-9]{1,18}', user_id or ''):
        return None
    with db() as conn:
        item = conn.execute('''SELECT u.id,u.name,u.email,u.phone,u.role,u.account_type,u.career,u.education_level,
            u.created_at,u.last_active,u.banned,u.email_verified,u.admin_approved,u.profile_photo_url,
            CASE WHEN EXISTS (SELECT 1 FROM google_identities gi WHERE gi.user_id=u.id) THEN 1 ELSE 0 END AS google_linked,
            CASE WHEN EXISTS (SELECT 1 FROM google_identities gi WHERE gi.user_id=u.id AND gi.origin='google_signup') THEN 1 ELSE 0 END AS google_signup
            FROM users u WHERE u.id=?''', (int(user_id),)).fetchone()
        if not item: return None
        before = conn.execute('SELECT COUNT(*) n FROM users WHERE id>?', (item['id'],)).fetchone()['n']
    admin_page = before // 50 + 1
    fields = [
        ('Name', item['name']), ('Email', item['email']), ('Phone', item['phone'] or 'Not provided'),
        ('Account type', item['account_type'] or 'Not provided'), ('Field of interest', item['career'] or 'Not provided'),
        ('Education level', item['education_level'] or 'Not provided'), ('Role', item['role'].title()),
        ('Account access', owner_user_access(item)), ('Email verification', 'Verified' if item['email_verified'] else 'Not verified'),
        ('Google sign-in', 'Connected' if item['google_linked'] else 'Not connected'),
        ('Joined', (item['created_at'] or '')[:10] or 'Unknown'), ('Last active', (item['last_active'] or '')[:10] or 'Never'),
    ]
    details = ''.join(f'<div><dt>{e(label)}</dt><dd>{e(value)}</dd></div>' for label, value in fields)
    body = f'''<section class='page-hero compact'><p class='eyebrow'>Owner-only profile</p><h1>{e(item['name'])}</h1>
      <p>Account information is private to the account holder and you as owner.</p></section>
      <section class='panel-section owner-profile'><p><a href='/admin/users'>← All users</a></p>
      <div class='owner-profile-head'><div class='owner-user-avatar large'>{owner_user_avatar(item)}</div>
      <div><h2>{e(item['name'])}</h2><p class='muted'>Account #{item['id']} · {e(owner_user_access(item))}</p></div></div>
      <dl class='owner-profile-details'>{details}</dl>
      <a class='cta-primary slim' href='/admin?users_page={admin_page}#user-{item['id']}'>Manage this account →</a></section>'''
    return page_shell('User profile', body, owner, 'users')


class ScholarHandler(BaseHTTPRequestHandler):
    server_version = "70ScholarMVP/1.0"
    def log_message(self, fmt, *args):
        message = fmt % args
        # Google authorization codes and state are one-time secrets. Redact the
        # entire callback query (including error responses) from request logs.
        message = re.sub(r'(/auth/google/callback)(?:\?[^\s"\']*)?', r'\1?[redacted]', message)
        message = re.sub(r'(?i)(token=)[^&\s"\']+', r'\1[redacted]', message)
        sys.stderr.write("[%s] %s\n" % (self.log_date_time_string(), message))
    def parse_cookies(self):
        c = cookies.SimpleCookie(); raw = self.headers.get("Cookie")
        if raw: c.load(raw)
        return c
    def current_user(self):
        morsel = self.parse_cookies().get(SESSION_COOKIE)
        if not morsel: return None
        with db() as conn:
            conn.execute("DELETE FROM sessions WHERE expires_at < ?", (now_iso(),))
            user = conn.execute("""SELECT u.*,s.csrf,s.expires_at,
                CASE WHEN EXISTS (SELECT 1 FROM google_identities gi WHERE gi.user_id=u.id) THEN 1 ELSE 0 END AS google_linked,
                CASE WHEN EXISTS (SELECT 1 FROM google_session_proofs gp JOIN google_identities gi ON gi.subject=gp.subject
                    WHERE gp.token_hash=s.token_hash AND gi.user_id=u.id) THEN 1 ELSE 0 END AS google_session
                FROM sessions s JOIN users u ON u.id=s.user_id
                WHERE s.token_hash=? AND s.expires_at>? AND u.banned=0 AND
                (u.email_verified=1 OR u.admin_approved=1 OR EXISTS
                    (SELECT 1 FROM google_session_proofs gp JOIN google_identities gi ON gi.subject=gp.subject
                     WHERE gp.token_hash=s.token_hash AND gi.user_id=u.id AND gi.origin='google_signup'))""",
                (token_hash(morsel.value),now_iso())).fetchone()
            if user:
                cutoff=(datetime.now(timezone.utc)-timedelta(minutes=2)).isoformat(timespec='seconds')
                if not user['last_active'] or user['last_active'] < cutoff:
                    conn.execute('UPDATE users SET last_active=? WHERE id=?', (now_iso(),user['id']))
            return user
    def send_html(self, text, status=200, headers=None):
        extra = dict(headers or {})
        referrer = extra.pop('Referrer-Policy', 'strict-origin')
        data=text.encode(); self.send_response(status); self.send_header("Content-Type","text/html; charset=utf-8"); self.send_header("Content-Length",str(len(data))); self.send_header("X-Content-Type-Options","nosniff"); self.send_header("Cache-Control","private, no-store"); self.send_header("Referrer-Policy",referrer)
        for k,v in extra.items(): self.send_header(k,v)
        self.end_headers(); self.wfile.write(data)
    def send_json(self, payload, status=200):
        data=json.dumps(payload).encode(); self.send_response(status); self.send_header("Content-Type","application/json"); self.send_header("Content-Length",str(len(data))); self.send_header("X-Content-Type-Options","nosniff"); self.send_header("Cache-Control","private, no-store"); self.end_headers(); self.wfile.write(data)
    def send_plain(self, text, content_type="text/plain", *, status=200, head=False):
        data=text.encode(); self.send_response(status); self.send_header("Content-Type", content_type + "; charset=utf-8"); self.send_header("Content-Length", str(len(data))); self.end_headers()
        if not head: self.wfile.write(data)

    def build_sitemap(self):
        base = search_site_base_url()
        if not base:
            return ''
        # The guides contain only general public advice, never private records or
        # the sign-in-gated opportunity catalogue.
        urls = ['/', '/signup', '/login', *growth_content.PUBLIC_CONTENT_PATHS]
        items = ''.join(f'<url><loc>{e(base + path)}</loc></url>' for path in urls)
        return "<?xml version='1.0' encoding='UTF-8'?><urlset xmlns='http://www.sitemaps.org/schemas/sitemap/0.9'>" + items + '</urlset>'

    def serve_robots(self, *, head=False):
        base = search_site_base_url()
        # Google requires the sitemap location here to be a fully qualified URL.
        sitemap = f'Sitemap: {base}/sitemap.xml\n' if base else ''
        return self.send_plain('User-agent: *\nAllow: /\n' + sitemap, 'text/plain', head=head)

    def serve_sitemap(self, *, head=False):
        sitemap = self.build_sitemap()
        if not sitemap:
            return self.send_plain('Sitemap URL configuration is unavailable.', status=503, head=head)
        return self.send_plain(sitemap, 'application/xml', head=head)
    def redirect(self, loc, headers=None):
        self.send_response(303); self.send_header("Location", loc)
        for k,v in (headers or {}).items(): self.send_header(k,v)
        self.end_headers()
    def read_body(self):
        return self.rfile.read(int(self.headers.get("Content-Length","0") or 0))
    def valid_upload_length(self):
        lengths = self.headers.get_all('Content-Length', [])
        if (len(lengths) != 1 or not re.fullmatch(r'[0-9]{1,12}', lengths[0])
                or self.headers.get('Transfer-Encoding')):
            self.close_connection = True
            self.send_json({'ok':False,'error':'A valid upload length is required.'},411)
            return False
        length = int(lengths[0])
        if length <= 0 or length > MAX_UPLOAD_REQUEST_BYTES:
            self.close_connection = True
            self.send_json({'ok':False,'error':'File is too large. The maximum is 10 MB.'},413)
            return False
        return True
    def run_bounded_upload(self, handler, user, api=True):
        slots = UPLOAD_SLOTS
        if not slots.acquire(blocking=False):
            self.close_connection = True
            if api: return self.send_json({'ok':False,'error':'Uploads are busy; please try again shortly.'},503)
            return self.send_html(render_notice('Uploads busy','Please try again shortly.',user),503)
        try:
            return handler(user)
        finally:
            slots.release()
    def read_form(self):
        return {k:v[0] for k,v in parse_qs(self.read_body().decode(errors="replace"), keep_blank_values=True).items()}
    def require_user(self):
        user = self.current_user()
        if not user:
            dest = self.path if self.path.startswith("/") else "/"
            self.redirect("/login?next=" + quote(dest, safe="/"))
            return None
        return user

    def gate(self, user) -> bool:
        """Return True when the request may proceed; otherwise send a login redirect."""
        if user: return True
        dest = self.path if self.path.startswith("/") else "/"
        # Encode the entire nested URL, so its search and filters survive login.
        self.redirect("/login?next=" + quote(dest, safe="/"))
        return False
    def verify_csrf(self, user, form=None):
        if not user: return False
        sent = form.get("csrf", "") if form is not None else self.headers.get("X-CSRF-Token", "")
        try: return secrets.compare_digest(sent, user["csrf"])
        except (TypeError, ValueError): return False
    def do_HEAD(self):
        parsed=urlparse(self.path); path=parsed.path
        if path == GOOGLE_VERIFICATION_PATH: return self.serve_google_verification(head=True)
        if path == BING_VERIFICATION_PATH: return self.serve_bing_verification(head=True)
        if path == '/robots.txt': return self.serve_robots(head=True)
        if path == '/sitemap.xml': return self.serve_sitemap(head=True)
        if path == '/favicon.ico': return self.serve_static('/static/favicon.ico', head=True)
        if path.startswith('/static/'): return self.serve_static(path, head=True)
        if path == '/slide-image': return self.serve_slide_image(parse_qs(parsed.query), head=True)
        user=self.current_user()
        if not path.startswith('/static/') and path not in PUBLIC_GET_PATHS and not self.gate(user): return
        if path in ('/admin/users', '/admin/user') and not is_admin(user):
            self.send_response(403); self.send_header('Cache-Control','private, no-store'); self.end_headers(); return
        self.send_response(200)
        self.send_header('Content-Type','text/plain; charset=utf-8' if path=='/version' else 'text/html; charset=utf-8')
        self.send_header('X-Content-Type-Options','nosniff')
        self.end_headers()
    def do_GET(self):
        parsed=urlparse(self.path); path=parsed.path; query=parse_qs(parsed.query)
        # Verification files are public and should not depend on a session
        # cookie or database availability.
        if path == GOOGLE_VERIFICATION_PATH: return self.serve_google_verification()
        if path == BING_VERIFICATION_PATH: return self.serve_bing_verification()
        user=self.current_user()
        if path == "/robots.txt": return self.serve_robots()
        if path == "/sitemap.xml": return self.serve_sitemap()
        if path == "/version": return self.send_plain(f"70Scholar {APP_VERSION} - privacy, owner review and funding - {APP_BUILD}", "text/plain")
        if path.startswith("/static/"): return self.serve_static(path)
        if path == "/favicon.ico": return self.serve_static('/static/favicon.ico')
        if path == "/slide-image": return self.serve_slide_image(query)
        if path.startswith("/uploads/profiles/"):
            if not self.gate(user): return None
            return self.serve_profile_upload(path, user)
        if path not in PUBLIC_GET_PATHS and not self.gate(user): return None
        if path == "/download": return self.serve_download(query, user)
        if path == "/admin/submission/preview": return self.serve_submission_preview(query, user)
        if path == "/": return self.send_html(render_home(user))
        if path == '/guides':
            return self.send_html(page_shell('Student Guides', growth_content.render_guides_index(), user, 'guides',
                description='Practical student guides to scholarships, international competitions and applications.', public_path=path))
        if path in growth_content.GUIDES:
            guide = growth_content.GUIDES[path]
            return self.send_html(page_shell(guide['title'], growth_content.render_guide(path), user, 'guides',
                description=guide['description'], public_path=path))
        if path == '/trust':
            return self.send_html(page_shell('Privacy, Review and Trust', growth_content.render_trust(render_public_stories()), user,
                description='Learn how 70Scholar handles account privacy, owner review, project support and student stories.', public_path=path))
        if path == "/signup": return self.send_html(render_auth("signup"))
        if path == "/login": return self.send_html(render_auth("login", next_url=query.get("next", [""])[0]))
        if path == '/auth/google/start': return self.start_google_auth('login', user)
        if path == '/auth/google/callback': return self.handle_google_callback(query, user)
        if path == "/verify-email": return self.handle_verify_email(query)
        if path == "/forgot-password": return self.send_html(render_forgot_password())
        if path == "/reset-password": return self.send_html(render_reset_password(query.get("token", [""])[0]))
        if path == "/opportunities":
            # Old competition-filter links continue to work in the new section.
            requested_type = (query.get('type', [''])[0] or '').strip().lower()
            if requested_type in COMPETITION_TYPES:
                target = {'type': 'Hackathon' if requested_type in ('hackathon', 'hackathons') else 'Competition'}
                for key in ('q', 'country', 'level', 'deadline'):
                    if query.get(key, [''])[0]: target[key] = query[key][0][:120]
                return self.redirect('/competitions?' + urlencode(target))
            return self.send_html(render_opportunities(user, query))
        if path == "/competitions": return self.send_html(render_competitions(user, query))
        if path == "/courses": return self.send_html(render_courses(user))
        if path == "/exams": return self.send_html(render_exams(user))
        if path == "/programs": return self.send_html(render_programs(user))
        if path == "/submit": return self.send_html(render_submit(user))
        if path == "/dashboard":
            user=self.require_user(); return None if not user else self.send_html(render_dashboard(user))
        if path == '/tracker':
            return self.send_html(render_tracker(user, 'Tracker updated.' if query.get('updated', [''])[0] == '1' else ''))
        if path == "/account":
            user=self.require_user()
            if not user: return None
            message = 'Google sign-in connected to your account.' if query.get('google', [''])[0] == 'linked' else ''
            return self.send_html(render_account(user, message))
        if path == "/messages":
            user=self.require_user(); return None if not user else self.send_html(render_messages(user))
        if path == "/workspace":
            user=self.require_user(); return None if not user else self.send_html(render_workspace(user, query))
        if path == "/admin":
            user=self.require_user();
            if not user: return None
            if not is_admin(user): return self.send_html(page_shell("Forbidden", "<section class='panel-section'><h1>Admin only</h1></section>", user), 403)
            return self.send_html(render_admin(user,query=query))
        if path == '/admin/opportunities':
            if not is_admin(user): return self.send_html(render_notice('Forbidden','Owner admin only.',user),403)
            message = 'Listing check recorded.' if query.get('checked', [''])[0] == '1' else ''
            return self.send_html(render_admin_opportunities(user, query, message))
        if path in ('/admin/users', '/admin/user'):
            if not is_admin(user): return self.send_html(render_notice('Forbidden','Owner admin only.',user),403)
            if path == '/admin/users': return self.send_html(render_owner_users(user, query))
            profile = render_owner_user_profile(user, query.get('id', [''])[0])
            if profile is None: return self.send_html(render_notice('User not found','This account could not be found.',user),404)
            return self.send_html(profile)
        if path == "/payment/start": return self.handle_payment_start(user, query)
        if path == "/payment/success": return self.handle_payment_success(user, query)
        if path == "/marketplace": return self.send_html(render_marketplace(user))
        if path == "/project": return self.send_html(render_project_detail(user, query.get("id", [""])[0]))
        return self.send_html(page_shell("Not found", "<section class='panel-section'><h1>Page not found</h1></section>", user), 404)
    def serve_google_verification(self, head=False):
        try:
            data = (ROOT / GOOGLE_VERIFICATION_FILE).read_bytes()
        except OSError:
            self.send_response(404); self.end_headers(); return
        self.send_response(200)
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.send_header('Content-Length', str(len(data)))
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.end_headers()
        if not head: self.wfile.write(data)

    def serve_bing_verification(self, head=False):
        try:
            data = (ROOT / BING_VERIFICATION_FILE).read_bytes()
        except OSError:
            self.send_response(404); self.end_headers(); return
        self.send_response(200)
        self.send_header('Content-Type', 'application/xml; charset=utf-8')
        self.send_header('Content-Length', str(len(data)))
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Cache-Control', 'no-cache')
        self.end_headers()
        if not head: self.wfile.write(data)

    def serve_static(self, path, head=False):
        target=(STATIC_DIR / path.removeprefix("/static/")).resolve()
        if STATIC_DIR.resolve() not in target.parents or not target.is_file(): self.send_response(404); self.end_headers(); return
        is_bundled_slide = target.parent == (STATIC_DIR / 'images' / 'slides').resolve()
        if is_bundled_slide:
            # Hiding a bundled photo also disables its old direct site URL. Its file
            # can still exist in the source repository, backups or prior copies.
            with db() as conn:
                visible=conn.execute('SELECT 1 FROM slideshow_photos WHERE bundled_path=?',(target.name,)).fetchone()
            if not visible: self.send_response(404); self.end_headers(); return
        data=target.read_bytes(); self.send_response(200)
        self.send_header("Content-Type", mimetypes.guess_type(str(target))[0] or "application/octet-stream")
        self.send_header("Content-Length", str(len(data)))
        self.send_header('X-Content-Type-Options','nosniff')
        if is_bundled_slide:
            # Owner removal should stop future photo loads; never retain them in
            # a browser cache merely for the sake of performance.
            self.send_header('Cache-Control','no-store')
        elif parse_qs(urlparse(self.path).query).get('v') == [APP_VERSION]:
            self.send_header('Cache-Control','public, max-age=86400, immutable')
        else:
            self.send_header('Cache-Control','public, max-age=300')
        self.end_headers()
        if not head:
            try: self.wfile.write(data)
            except (BrokenPipeError, ConnectionResetError): pass  # A visitor navigated away.
    def serve_slide_image(self, query, head=False):
        raw_id=query.get('id',[''])[0]
        if not raw_id.isdigit() or len(raw_id)>18:
            self.send_response(404); self.end_headers(); return
        with db() as conn:
            row=conn.execute("SELECT data FROM slideshow_photos WHERE id=? AND bundled_path=''",(int(raw_id),)).fetchone()
        if not row or row['data'] is None:
            self.send_response(404); self.end_headers(); return
        try:
            data=read_cloud_or_database('slide', raw_id, row['data'], MAX_SLIDE_UPLOAD_BYTES)
        except private_storage.StorageError:
            self.send_response(503); self.end_headers(); return
        self.send_response(200)
        self.send_header('Content-Type','image/jpeg')
        self.send_header('Content-Length',str(len(data)))
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Content-Security-Policy',"default-src 'none'; sandbox")
        # Removal should make the URL unavailable instead of leaving a long-lived browser cache.
        self.send_header('Cache-Control','no-store')
        self.end_headers()
        if not head: self.wfile.write(data)

    def serve_profile_upload(self, path, user):
        rel = path.removeprefix('/uploads/profiles/')
        match = re.fullmatch(r'user-(\d+)-[a-f0-9]+\.(?:jpg|jpeg|png|gif|webp)', rel, re.I)
        if not match or (int(match.group(1)) != user['id'] and not is_admin(user)):
            self.send_response(403); self.end_headers(); return
        with db() as conn:
            photo=conn.execute('SELECT data,mime FROM media_objects WHERE storage_key=? AND owner_id=? AND project_id IS NULL',
                               ('profiles/'+rel,int(match.group(1)))).fetchone()
        if photo:
            try:
                data=read_cloud_or_database('media', 'profiles/'+rel, photo['data'], MAX_PROFILE_UPLOAD_BYTES)
            except private_storage.StorageError:
                self.send_response(503); self.end_headers(); return
            ctype=photo['mime']
        else:
            # Read-only fallback for pre-migration files, if the operator has moved them.
            base = (UPLOAD_DIR / 'profiles').resolve(); target=(base / rel).resolve()
            if not target.is_file() or target.parent != base:
                self.send_response(404); self.end_headers(); return
            data=target.read_bytes(); ctype=mimetypes.guess_type(str(target))[0] or 'application/octet-stream'
        self.send_response(200)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length',str(len(data))); self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Cache-Control','private, no-store'); self.end_headers(); self.wfile.write(data)

    def serve_download(self, query, user):
        asset_id=query.get('id',[''])[0]
        if not asset_id.isdigit(): self.send_response(404); self.end_headers(); return
        with db() as conn:
            asset=conn.execute('SELECT a.*,p.status,p.user_id owner_id FROM assets a JOIN projects p ON p.id=a.project_id WHERE a.id=?',(int(asset_id),)).fetchone()
        if not asset or (asset['status'] != 'public' and user['id'] != asset['owner_id'] and not is_admin(user)):
            self.send_response(403 if asset else 404); self.end_headers(); return
        stored=asset['stored_path']
        if stored.startswith('db:'):
            with db() as conn:
                media=conn.execute('SELECT data FROM media_objects WHERE storage_key=? AND owner_id=? AND project_id=?',
                    (stored[3:],asset['owner_id'],asset['project_id'])).fetchone()
            if not media: self.send_response(404); self.end_headers(); return
            try:
                data=read_cloud_or_database('media', stored[3:], media['data'], MAX_UPLOAD_BYTES)
            except private_storage.StorageError:
                self.send_response(503); self.end_headers(); return
        else:
            root=UPLOAD_DIR.resolve(); path=Path(stored).resolve()
            if root not in path.parents or not path.is_file():
                # Legacy flat uploads can be moved to the configured upload directory.
                name=Path(stored).name
                expected=rf"{asset['project_id']}-[a-f0-9]{{16}}-[A-Za-z0-9._-]+"
                path=(root/name).resolve() if re.fullmatch(expected,name) else root
            if root not in path.parents or not path.is_file(): self.send_response(404); self.end_headers(); return
            data=path.read_bytes()
        safe_mimes={'image/jpeg':'.jpg','image/png':'.png','image/gif':'.gif','image/webp':'.webp','video/mp4':'.mp4','video/webm':'.webm'}
        inline = bool(query.get('inline')) and asset['mime'] in safe_mimes
        ctype=asset['mime'] if inline else 'application/octet-stream'
        suffix=safe_mimes.get(asset['mime'], '.bin')
        self.send_response(200); self.send_header('Content-Type',ctype); self.send_header('Content-Length',str(len(data)))
        self.send_header('X-Content-Type-Options','nosniff'); self.send_header('Content-Security-Policy',"sandbox; default-src 'none'")
        self.send_header('Cache-Control','private, no-store')
        self.send_header('Content-Disposition',f"{'inline' if inline else 'attachment'}; filename=\"project-file-{asset['id']}{suffix}\"")
        self.end_headers(); self.wfile.write(data)

    def serve_submission_preview(self, query, user):
        if not is_admin(user): self.send_response(403); self.end_headers(); return
        sid=query.get('id',[''])[0]
        if not sid.isdigit(): self.send_response(404); self.end_headers(); return
        with db() as conn:
            row=conn.execute('SELECT fetched_image FROM opportunity_submissions WHERE id=?',(int(sid),)).fetchone()
        if not row or not row['fetched_image']: self.send_response(404); self.end_headers(); return
        try:
            data, ctype=safe_http_get_bytes(row['fetched_image'],max_bytes=2_000_000)
            ctype=ctype.split(';')[0].strip()
            if ctype not in ('image/jpeg','image/png','image/gif','image/webp'): raise ValueError('Unsupported image')
        except Exception:
            self.send_response(404); self.end_headers(); return
        self.send_response(200); self.send_header('Content-Type',ctype); self.send_header('Content-Length',str(len(data)))
        self.send_header('X-Content-Type-Options','nosniff'); self.send_header('Cache-Control','private, max-age=300'); self.end_headers(); self.wfile.write(data)
    def do_POST(self):
        # Browser form submissions should originate from this host, including the
        # unauthenticated login form. API clients without Origin still use CSRF
        # tokens for authenticated actions.
        origin=self.headers.get('Origin')
        if origin:
            try:
                parsed_origin=urlparse(origin)
                same_origin=(parsed_origin.scheme in ('http','https') and
                    parsed_origin.netloc.lower()==self.headers.get('Host','').lower() and
                    not parsed_origin.path and not parsed_origin.query and not parsed_origin.fragment)
            except Exception:
                same_origin=False
            if not same_origin:
                return self.send_html(render_notice('Security check failed','Please submit this form from the 70Scholar website.'),403)
        path=urlparse(self.path).path; user=self.current_user()
        if path not in PUBLIC_POST_PATHS and not self.gate(user): return None
        if path == "/signup": return self.handle_signup(self.read_form())
        if path == "/login": return self.handle_login(self.read_form())
        if path == "/verify-email": return self.handle_verify_email_code(self.read_form())
        if path == "/forgot-password": return self.handle_forgot_password(self.read_form())
        if path == "/reset-password": return self.handle_reset_password(self.read_form())
        if path == '/account/google/connect':
            form=self.read_form()
            if not self.verify_csrf(user,form): return self.send_html(render_notice('Security check failed','Please reload and try again.',user),403)
            return self.start_google_auth('link', user)
        if path == "/account/verify-email":
            form=self.read_form()
            if not self.verify_csrf(user,form): return self.send_html(render_notice('Security check failed','Please reload the page and try again.',user),403)
            if user['email_verified']: return self.send_html(render_account(user,'Your email is already verified.'))
            try:
                send_verification_email(user['id'],user['email'],user['name'])
                proof = 'code' if selected_email_provider() == 'brevo' else 'link'
                return self.send_html(render_account(user,f'A verification {proof} was requested. Check your inbox and spam folder.'))
            except Exception:
                print('Verification email request failed.',file=sys.stderr)
                return self.send_html(render_account(user,'Email delivery is unavailable. Your email remains unverified; please try again later.'),503)
        if path == "/account/name":
            form=self.read_form();
            if not user: return self.redirect("/login")
            if not self.verify_csrf(user, form): return self.send_html(page_shell("Security check failed", "<section class='panel-section'>CSRF check failed.</section>", user), 403)
            return self.handle_account_name(user, form)
        if path == "/account/password":
            form=self.read_form();
            if not user: return self.redirect("/login")
            if not self.verify_csrf(user, form): return self.send_html(page_shell("Security check failed", "<section class='panel-section'>CSRF check failed.</section>", user), 403)
            return self.handle_account_password(user, form)
        if path == "/api/profile-photo": return self.run_bounded_upload(self.handle_profile_photo, user)
        if path == "/logout":
            form=self.read_form()
            if user and self.verify_csrf(user, form):
                morsel=self.parse_cookies().get(SESSION_COOKIE)
                if morsel:
                    with db() as conn: conn.execute("DELETE FROM sessions WHERE token_hash=?", (token_hash(morsel.value),))
            return self.redirect("/", {"Set-Cookie":f"{SESSION_COOKIE}=; Max-Age=0; Path=/; HttpOnly; SameSite=Lax"})
        if path == "/bookmark":
            form=self.read_form()
            if not user: return self.redirect("/login")
            if not self.verify_csrf(user, form): return self.send_html(page_shell("Security check failed", "<section class='panel-section'>CSRF check failed.</section>", user), 403)
            oid=form.get("opportunity_id", "")
            destination = '/opportunities'
            if re.fullmatch(r'[0-9]{1,18}', oid):
                with db() as conn:
                    conn.execute('BEGIN IMMEDIATE')
                    item = conn.execute('SELECT id,type,title FROM opportunities WHERE id=?', (int(oid),)).fetchone()
                    if item:
                        destination = '/competitions' if is_competition_listing(item) else '/opportunities'
                        if conn.execute("SELECT 1 FROM bookmarks WHERE user_id=? AND opportunity_id=?", (user["id"], int(oid))).fetchone():
                            conn.execute("DELETE FROM application_tracker WHERE user_id=? AND opportunity_id=?", (user['id'], int(oid)))
                            conn.execute("DELETE FROM bookmarks WHERE user_id=? AND opportunity_id=?", (user['id'], int(oid)))
                        else:
                            conn.execute("INSERT OR IGNORE INTO bookmarks(user_id,opportunity_id,created_at) VALUES(?,?,?)", (user['id'], int(oid), now_iso()))
                # Only the two local catalogue views or the tracker may be used as
                # a return destination. Rebuild known parameters to prevent an open redirect.
                raw_return = form.get('return_to', '')
                try:
                    parsed = urlparse(raw_return)
                    if (len(raw_return) <= 1500 and not parsed.scheme and not parsed.netloc and not parsed.fragment
                        and not any(ord(c) < 32 or c == '\\' for c in raw_return)):
                        if parsed.path == '/tracker' and not parsed.query:
                            destination = '/tracker'
                        elif parsed.path == destination:
                            values = parse_qs(parsed.query)
                            safe = {k: values[k][0][:120] for k in ('q','type','country','level','deadline') if values.get(k)}
                            if safe: destination += '?' + urlencode(safe)
                except ValueError:
                    pass
            return self.redirect(destination)
        if path == '/tracker/update':
            form=self.read_form()
            if not self.verify_csrf(user, form): return self.send_html(render_notice('Security check failed','Please reload and try again.',user),403)
            return self.handle_tracker_update(user, form)
        if path == "/project/save":
            form=self.read_form()
            if not user: return self.redirect("/login")
            if not self.verify_csrf(user, form): return self.send_html(page_shell("Security check failed", "<section class='panel-section'>CSRF check failed.</section>", user), 403)
            return self.handle_project_save(user, form)
        if path == "/admin/email/test":
            if not is_admin(user): return self.send_html(page_shell("Forbidden", "<section class='panel-section'>Owner admin only.</section>", user), 403)
            form = self.read_form()
            if not self.verify_csrf(user, form): return self.send_html(page_shell("Security check failed", "<section class='panel-section'>CSRF check failed.</section>", user), 403)
            return self.handle_admin_email_test(user)
        if path == "/admin/slideshow/add":
            if not is_admin(user): return self.send_html(page_shell("Forbidden", "<section class='panel-section'>Owner admin only.</section>", user), 403)
            return self.run_bounded_upload(self.handle_admin_slide_add, user, api=False)
        if path == "/admin/slideshow/remove":
            if not is_admin(user): return self.send_html(page_shell("Forbidden", "<section class='panel-section'>Owner admin only.</section>", user), 403)
            form=self.read_form()
            if not self.verify_csrf(user,form): return self.send_html(page_shell("Security check failed", "<section class='panel-section'>CSRF check failed.</section>", user),403)
            return self.handle_admin_slide_remove(user,form)
        if path in ('/admin/opportunity/check', '/admin/story/add', '/admin/story/delete'):
            if not is_admin(user): return self.send_html(render_notice('Forbidden','Owner admin only.',user),403)
            form=self.read_form()
            if not self.verify_csrf(user,form): return self.send_html(render_notice('Security check failed','Please reload and try again.',user),403)
            return {'/admin/opportunity/check': self.handle_admin_check_opportunity,
                    '/admin/story/add': self.handle_admin_story_add,
                    '/admin/story/delete': self.handle_admin_story_delete}[path](user,form)
        if path == "/admin/opportunity/add":
            form=self.read_form();
            if not user: return self.redirect("/login")
            if not is_admin(user): return self.send_html(page_shell("Forbidden", "<section class='panel-section'>Admin only.</section>", user), 403)
            if not self.verify_csrf(user, form): return self.send_html(page_shell("Security check failed", "<section class='panel-section'>CSRF check failed.</section>", user), 403)
            return self.handle_admin_add_opportunity(user, form)
        if path == "/admin/sync":
            form=self.read_form();
            if not user: return self.redirect("/login")
            if not is_admin(user): return self.send_html(page_shell("Forbidden", "<section class='panel-section'>Admin only.</section>", user), 403)
            if not self.verify_csrf(user, form): return self.send_html(page_shell("Security check failed", "<section class='panel-section'>CSRF check failed.</section>", user), 403)
            imported, message = sync_opportunities_from_feeds(); return self.send_html(render_admin(user, f"Imported {imported} opportunities. {message}"))
        if path == "/admin/project/action":
            form=self.read_form();
            if not user: return self.redirect("/login")
            if not is_admin(user): return self.send_html(page_shell("Forbidden", "<section class='panel-section'>Admin only.</section>", user), 403)
            if not self.verify_csrf(user, form): return self.send_html(page_shell("Security check failed", "<section class='panel-section'>CSRF check failed.</section>", user), 403)
            return self.handle_admin_project_action(user, form)
        if path == "/admin/user/role":
            form=self.read_form();
            if not user: return self.redirect("/login")
            if not is_admin(user): return self.send_html(page_shell("Forbidden", "<section class='panel-section'>Owner admin only.</section>", user), 403)
            if not self.verify_csrf(user, form): return self.send_html(page_shell("Security check failed", "<section class='panel-section'>CSRF check failed.</section>", user), 403)
            return self.handle_admin_user_role(user, form)
        if path == "/admin/user/action":
            form=self.read_form();
            if not user: return self.redirect("/login")
            if not is_admin(user): return self.send_html(page_shell("Forbidden", "<section class='panel-section'>Owner admin only.</section>", user), 403)
            if not self.verify_csrf(user, form): return self.send_html(page_shell("Security check failed", "<section class='panel-section'>CSRF check failed.</section>", user), 403)
            return self.handle_admin_user_action(user, form)
        if path == "/opportunity/submit":
            form=self.read_form()
            if not self.verify_csrf(user, form): return self.send_html(page_shell("Security check failed", "<section class='panel-section'>CSRF check failed.</section>", user), 403)
            return self.handle_opportunity_submission(user, form)
        if path == "/opportunity/submit-link":
            form=self.read_form()
            if not self.verify_csrf(user, form): return self.send_html(page_shell("Security check failed", "CSRF check failed.", user), 403)
            return self.handle_link_submission(user, form)
        if path == "/course/enrol":
            form=self.read_form()
            if not self.verify_csrf(user, form): return self.send_html(page_shell("Security check failed", "<section class='panel-section'>CSRF check failed.</section>", user), 403)
            return self.handle_course_enrol(user, form)
        if path == "/admin/submission/action":
            form=self.read_form()
            if not is_admin(user): return self.send_html(page_shell("Forbidden", "Owner admin only.", user), 403)
            if not self.verify_csrf(user, form): return self.send_html(page_shell("Security check failed", "CSRF check failed.", user), 403)
            return self.handle_submission_action(user, form)
        if path == "/admin/auto-sync":
            form=self.read_form()
            if not is_admin(user): return self.send_html(page_shell("Forbidden", "Owner admin only.", user), 403)
            if not self.verify_csrf(user, form): return self.send_html(page_shell("Security check failed", "CSRF check failed.", user), 403)
            on = "1" if form.get("enabled") == "1" else "0"
            set_setting("auto_sync", on)
            if on == "1": set_setting("auto_sync_last", "0")
            return self.send_html(render_admin(user, f"Auto-import {'enabled' if on == '1' else 'disabled'}."))
        if path == "/admin/source/add":
            form=self.read_form()
            if not is_admin(user): return self.send_html(page_shell("Forbidden", "Owner admin only.", user), 403)
            if not self.verify_csrf(user, form): return self.send_html(page_shell("Security check failed", "CSRF check failed.", user), 403)
            url=(form.get("url") or "").strip()
            if urlparse(url).scheme not in ("http","https"):
                return self.send_html(render_admin(user, "Enter a valid http or https link."), 400)
            with db() as conn:
                conn.execute("INSERT OR IGNORE INTO feed_sources(url,added_at) VALUES(?,?)", (url, now_iso()))
            return self.send_html(render_admin(user, "Source link saved. Use 'Fetch now' to import its listings."))
        if path == "/admin/source/fetch":
            form=self.read_form()
            if not is_admin(user): return self.send_html(page_shell("Forbidden", "Owner admin only.", user), 403)
            if not self.verify_csrf(user, form): return self.send_html(page_shell("Security check failed", "CSRF check failed.", user), 403)
            url=(form.get("url") or form.get("source") or "").strip()
            if urlparse(url).scheme not in ("http","https"):
                return self.send_html(render_admin(user, "Enter a valid http or https link."), 400)
            try:
                items=fetch_feed_items(url)
                added=import_feed_items(items, url)
                return self.send_html(render_admin(user, f"Fetched {len(items)} items; imported {added} new listings from your link."))
            except Exception as ex:
                return self.send_html(render_admin(user, f"Could not fetch that link: {str(ex)[:160]}"), 400)
        if path == "/admin/source/delete":
            form=self.read_form()
            if not is_admin(user): return self.send_html(page_shell("Forbidden", "Owner admin only.", user), 403)
            if not self.verify_csrf(user, form): return self.send_html(page_shell("Security check failed", "CSRF check failed.", user), 403)
            if form.get("source_id","").isdigit():
                with db() as conn: conn.execute("DELETE FROM feed_sources WHERE id=?", (int(form["source_id"]),))
            return self.send_html(render_admin(user, "Source removed."))
        if path == "/admin/opportunity/delete":
            form=self.read_form();
            if not user: return self.redirect("/login")
            if not is_admin(user): return self.send_html(page_shell("Forbidden", "<section class='panel-section'>Admin only.</section>", user), 403)
            if not self.verify_csrf(user, form): return self.send_html(page_shell("Security check failed", "<section class='panel-section'>CSRF check failed.</section>", user), 403)
            return self.handle_admin_delete_opportunity(user, form)
        if path in ("/admin/payment/settings", "/admin/payment/action", "/admin/disbursement", "/admin/message/settings", "/admin/message/review"):
            form=self.read_form()
            if not is_admin(user): return self.send_html(page_shell('Forbidden','Owner admin only.',user),403)
            if not self.verify_csrf(user,form): return self.send_html(page_shell('Security check failed','CSRF check failed.',user),403)
            return {
                '/admin/payment/settings': self.handle_payment_settings,
                '/admin/payment/action': self.handle_admin_payment_action,
                '/admin/disbursement': self.handle_admin_disbursement,
                '/admin/message/settings': self.handle_message_settings,
                '/admin/message/review': self.handle_message_review,
            }[path](user,form)
        if path == "/project/message": return self.handle_project_message(user, self.read_form())
        if path == "/pledge": return self.handle_pledge(user, self.read_form())
        if path == "/api/upload": return self.run_bounded_upload(self.handle_upload, user)
        return self.send_html(page_shell("Not found", "<section class='panel-section'><h1>Page not found</h1></section>", user), 404)
    def consume_email_token(self, token, purpose):
        if not token: return None
        th = token_hash(token)
        with db() as conn:
            conn.execute('BEGIN IMMEDIATE')
            row = conn.execute("SELECT * FROM email_tokens WHERE token_hash=? AND purpose=? AND used_at='' AND expires_at > ?", (th, purpose, now_iso())).fetchone()
            if not row: return None
            conn.execute("UPDATE email_tokens SET used_at=? WHERE id=?", (now_iso(), row["id"]))
            return row
    def finish_email_verification(self, token, *, is_code=False):
        row = self.consume_email_token(token, 'verify_email')
        if not row:
            if is_code:
                return self.send_html(render_verify_email('That verification code is invalid or expired.'), 400)
            return self.send_html(render_notice('Verification failed', 'That verification link is invalid or expired.'), 400)
        with db() as conn:
            conn.execute('UPDATE users SET email_verified=1 WHERE id=?', (row['user_id'],))
        return self.send_html(render_notice('Email verified', 'Your email has been verified. You can now log in.'))

    def handle_verify_email(self, query):
        # Preserve old Bird/SMTP links; bare URLs show a form for Brevo codes.
        token = query.get('token', [''])[0]
        if not token:
            return self.send_html(render_verify_email())
        return self.finish_email_verification(token)

    def handle_verify_email_code(self, form):
        code = normalize_email_code(form.get('code', ''))
        return self.finish_email_verification(code, is_code=True)

    def handle_forgot_password(self, form):
        email=form.get("email","").strip().lower()
        with db() as conn:
            user=conn.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
        if user and EMAIL_ENABLED:
            try: send_password_reset_email(user['id'],user['email'],user['name'])
            except Exception: print('Password reset email request failed.',file=sys.stderr)
        proof = 'code' if selected_email_provider() == 'brevo' else 'link'
        return self.send_html(render_forgot_password(f'If that account exists and email delivery is available, a reset {proof} has been requested. Check your inbox and spam folder.'))

    def handle_reset_password(self, form):
        legacy_token=form.get('token',''); password=form.get('password','')
        token=legacy_token or normalize_email_code(form.get('code',''))
        if len(password)<8: return self.send_html(render_reset_password(legacy_token, 'Password must be at least 8 characters.'), 400)
        row=self.consume_email_token(token, 'password_reset')
        if not row: return self.send_html(render_notice('Reset failed', 'That password reset link or code is invalid or expired.'), 400)
        salt, hashed=hash_password(password)
        with db() as conn:
            conn.execute('BEGIN IMMEDIATE')
            conn.execute("UPDATE users SET salt=?, password_hash=? WHERE id=?", (salt, hashed, row["user_id"]))
            conn.execute("DELETE FROM sessions WHERE user_id=?", (row["user_id"],))
        return self.send_html(render_notice("Password reset", "Your password has been updated. Please log in with the new password."))
    def google_cookie(self, value='', *, clear=False):
        secure = ('; Secure' if require_secure_cookie(self.headers) else '')
        age = 0 if clear else GOOGLE_FLOW_SECONDS
        return f'{GOOGLE_STATE_COOKIE}={value}; Path=/auth/google; HttpOnly; SameSite=Lax; Max-Age={age}{secure}'

    def google_failure(self, message, user=None, status=400):
        return self.send_html(render_notice('Google sign-in', message, user), status,
            {'Set-Cookie':self.google_cookie(clear=True), 'Referrer-Policy':'no-referrer'})

    def google_redirect(self, location, *, session_cookie=''):
        self.send_response(303)
        self.send_header('Location', location)
        self.send_header('Cache-Control', 'private, no-store')
        self.send_header('Referrer-Policy', 'no-referrer')
        self.send_header('Set-Cookie', self.google_cookie(clear=True))
        if session_cookie: self.send_header('Set-Cookie', session_cookie)
        self.end_headers()

    def start_google_auth(self, flow, user):
        if not google_signin_ready():
            return self.google_failure('Google sign-in is not configured yet. Please use your existing sign-in method.', user, 503)
        if flow not in ('login','link'):
            return self.google_failure('Please try again.', user)
        if flow == 'login' and user:
            return self.redirect('/account')
        if flow == 'link' and not user:
            return self.redirect('/login')
        session = self.parse_cookies().get(SESSION_COOKIE) if flow == 'link' else None
        if flow == 'link' and not session:
            return self.google_failure('Please sign in again before connecting Google.', user, 403)
        if flow == 'link' and user['google_linked']:
            return self.redirect('/account')
        state, nonce, verifier = secrets.token_urlsafe(32), secrets.token_urlsafe(32), google_oauth.new_pkce_verifier()
        bound_hash = token_hash(session.value) if session else ''
        expires = (datetime.now(timezone.utc) + timedelta(seconds=GOOGLE_FLOW_SECONDS)).isoformat(timespec='seconds')
        old_cookie = self.parse_cookies().get(GOOGLE_STATE_COOKIE)
        too_many = False
        with db() as conn:
            conn.execute('BEGIN IMMEDIATE')
            conn.execute('DELETE FROM google_auth_states WHERE expires_at<?', (now_iso(),))
            if old_cookie and re.fullmatch(r'[A-Za-z0-9_-]{43}', old_cookie.value):
                conn.execute('DELETE FROM google_auth_states WHERE state_hash=?', (token_hash(old_cookie.value),))
            too_many = conn.execute('SELECT COUNT(*) n FROM google_auth_states').fetchone()['n'] >= 2000
            if not too_many:
                conn.execute('''INSERT INTO google_auth_states(state_hash,verifier,nonce,flow,bound_user_id,bound_session_hash,expires_at)
                    VALUES(?,?,?,?,?,?,?)''', (token_hash(state),verifier,nonce,flow,user['id'] if user else None,bound_hash,expires))
        if too_many:
            return self.google_failure('Google sign-in is busy. Please try again later.', user, 503)
        url = google_oauth.authorization_url(GOOGLE_CLIENT_ID, google_redirect_uri(), state, nonce, verifier)
        return self.redirect(url, {'Set-Cookie':self.google_cookie(state), 'Cache-Control':'private, no-store',
                                   'Referrer-Policy':'no-referrer'})

    def handle_google_callback(self, query, user):
        if not google_signin_ready():
            return self.google_failure('Google sign-in is not configured yet.', user, 503)
        state_values = query.get('state', [])
        state = state_values[0] if len(state_values) == 1 else ''
        state_cookie = self.parse_cookies().get(GOOGLE_STATE_COOKIE)
        if (not re.fullmatch(r'[A-Za-z0-9_-]{43}', state) or not state_cookie or
                not re.fullmatch(r'[A-Za-z0-9_-]{43}', state_cookie.value) or
                not secrets.compare_digest(state, state_cookie.value)):
            return self.google_failure('This sign-in request is invalid or expired. Please start again.', user)
        with db() as conn:
            # An advisory lock on PostgreSQL / write lock on SQLite makes each
            # state single-use even when two callbacks arrive at the same time.
            conn.execute('BEGIN IMMEDIATE')
            saved = conn.execute('SELECT * FROM google_auth_states WHERE state_hash=?', (token_hash(state),)).fetchone()
            conn.execute('DELETE FROM google_auth_states WHERE state_hash=?', (token_hash(state),))
        if not saved or saved['expires_at'] <= now_iso():
            return self.google_failure('This sign-in request is invalid or expired. Please start again.', user)
        flow = saved['flow']
        if flow == 'link':
            session = self.parse_cookies().get(SESSION_COOKIE)
            if (not user or not session or user['id'] != saved['bound_user_id'] or
                    not secrets.compare_digest(token_hash(session.value), saved['bound_session_hash'])):
                return self.google_failure('Your original 70Scholar session ended. Sign in again before connecting Google.', user, 403)
        elif flow == 'login':
            if user:
                return self.google_failure('You are already signed in. Use Account settings to connect Google.', user, 409)
        else:
            return self.google_failure('This sign-in request is invalid. Please start again.', user)
        if query.get('error'):
            return self.google_failure('Google sign-in was cancelled or could not be completed. Please try again.', user)
        code_values = query.get('code', [])
        code = code_values[0] if len(code_values) == 1 else ''
        if not code or len(code) > 4096 or any(ord(ch) <= 32 or ord(ch) == 127 for ch in code):
            return self.google_failure('This sign-in request is invalid. Please start again.', user)
        try:
            identity = google_oauth.exchange_and_verify(code, saved['verifier'], saved['nonce'],
                client_id=GOOGLE_CLIENT_ID, client_secret=GOOGLE_CLIENT_SECRET, redirect_uri=google_redirect_uri())
        except google_oauth.GoogleSignInError:
            return self.google_failure('Google could not verify this sign-in. Please try again.', user, 503)
        allowed = google_test_allowlist()
        if allowed and identity['email'] not in allowed:
            return self.google_failure('This Google account is not enabled for the current test. Please contact the owner.', user, 403)
        if flow == 'link':
            return self.finish_google_link(identity, user, saved['bound_session_hash'])
        return self.finish_google_login(identity)

    def finish_google_link(self, identity, user, bound_session_hash):
        problem = ''
        try:
            with db() as conn:
                conn.execute('BEGIN IMMEDIATE')
                current = conn.execute('''SELECT u.id,u.email,u.banned FROM users u JOIN sessions s ON s.user_id=u.id
                    WHERE u.id=? AND s.token_hash=? AND s.expires_at>?
                      AND (u.email_verified=1 OR u.admin_approved=1)''',
                    (user['id'],bound_session_hash,now_iso())).fetchone()
                already = conn.execute('SELECT subject,user_id FROM google_identities WHERE subject=? OR user_id=?',
                                       (identity['subject'],user['id'])).fetchall()
                if not current or current['banned']:
                    problem = 'Your session ended. Sign in again before connecting Google.'
                elif identity['email'] != current['email'].strip().lower():
                    problem = 'Use a Google account with the same email as your 70Scholar account.'
                elif any(row['subject'] != identity['subject'] or row['user_id'] != user['id'] for row in already):
                    problem = 'That Google account is already connected, or this account has a different Google connection.'
                elif not already:
                    conn.execute('INSERT INTO google_identities(subject,user_id,email_snapshot,created_at,origin) VALUES(?,?,?,?,?)',
                                 (identity['subject'],user['id'],identity['email'],now_iso(),'linked_existing'))
        except DB_INTEGRITY_ERRORS:
            problem = 'The account connection changed. Please try again from Account settings.'
        if problem: return self.google_failure(problem, user, 409)
        return self.google_redirect('/account?google=linked')

    def finish_google_login(self, identity):
        """Issue a Google-proven session without silently merging accounts."""
        problem, status, session_cookie = '', 409, ''
        token=secrets.token_urlsafe(36); csrf=secrets.token_urlsafe(24)
        expires=(datetime.now(timezone.utc)+timedelta(days=14)).isoformat(timespec='seconds')
        try:
            with db() as conn:
                conn.execute('BEGIN IMMEDIATE')
                linked = conn.execute('''SELECT u.id,u.banned,u.email_verified,u.admin_approved,gi.origin
                    FROM google_identities gi JOIN users u ON u.id=gi.user_id
                    WHERE gi.subject=?''', (identity['subject'],)).fetchone()
                if linked and linked['banned']:
                    problem, status = 'This account is blocked. Contact the owner for a review.', 403
                elif linked and linked['origin'] == 'linked_existing' and not (linked['email_verified'] or linked['admin_approved']):
                    # Linking is an additional sign-in method, not a way to bypass
                    # an existing account's verification/owner-grant requirement.
                    problem, status = ('This existing account needs email verification or an owner access grant. '
                                       'Please contact the owner.'), 403
                elif linked:
                    uid = linked['id']
                elif conn.execute('SELECT id FROM users WHERE lower(email)=lower(?)', (identity['email'],)).fetchone():
                    problem = ('An existing 70Scholar account uses this email. Sign in with your 70Scholar password, '
                               'then connect Google in Account settings. If you cannot sign in, contact the owner.')
                else:
                    # An unguessable password is not shown or emailed. A Google
                    # claim does not falsely mark the local email as verified.
                    salt, hashed = hash_password(secrets.token_urlsafe(48))
                    uid = conn.execute('''INSERT INTO users(name,email,password_hash,salt,role,email_verified,admin_approved,created_at)
                        VALUES(?,?,?,?,?,?,?,?)''', (identity['name'],identity['email'],hashed,salt,'student',0,0,now_iso())).lastrowid
                    conn.execute('INSERT INTO google_identities(subject,user_id,email_snapshot,created_at,origin) VALUES(?,?,?,?,?)',
                                 (identity['subject'],uid,identity['email'],now_iso(),'google_signup'))
                if not problem:
                    hashed_token = token_hash(token)
                    conn.execute('INSERT INTO sessions(token_hash,user_id,csrf,created_at,expires_at) VALUES(?,?,?,?,?)',
                                 (hashed_token,uid,csrf,now_iso(),expires))
                    conn.execute('INSERT INTO google_session_proofs(token_hash,subject) VALUES(?,?)',
                                 (hashed_token,identity['subject']))
                    conn.execute('UPDATE users SET last_active=? WHERE id=?', (now_iso(),uid))
                    secure = ('; Secure' if require_secure_cookie(self.headers) else '')
                    session_cookie = f'{SESSION_COOKIE}={token}; Path=/; HttpOnly; SameSite=Lax; Max-Age={14*24*60*60}{secure}'
        except DB_INTEGRITY_ERRORS:
            problem = 'The account changed during sign-in. Please try again or contact the owner.'
        if problem: return self.google_failure(problem, status=status)
        return self.google_redirect('/dashboard', session_cookie=session_cookie)

    def create_session_and_redirect(self, email, location, password_state):
        token=secrets.token_urlsafe(36); csrf=secrets.token_urlsafe(24); expires=datetime.now(timezone.utc)+timedelta(days=14)
        with db() as conn:
            conn.execute('BEGIN IMMEDIATE')
            row=conn.execute("SELECT id,salt,password_hash FROM users WHERE email=? AND banned=0 AND (email_verified=1 OR admin_approved=1)",(email,)).fetchone()
            # Reject a password reset/change racing the earlier password check.
            if not row or (row['salt'],row['password_hash']) != password_state:
                return self.send_html(render_auth('login','This account cannot sign in. Please try again.'),403)
            conn.execute('INSERT INTO sessions(token_hash,user_id,csrf,created_at,expires_at) VALUES(?,?,?,?,?)',(token_hash(token),row['id'],csrf,now_iso(),expires.isoformat(timespec='seconds')))
            conn.execute('UPDATE users SET last_active=? WHERE id=?',(now_iso(),row['id']))
        secure = ('; Secure' if require_secure_cookie(self.headers) else '')
        self.redirect(location, {'Set-Cookie':f'{SESSION_COOKIE}={token}; Path=/; HttpOnly; SameSite=Lax; Max-Age={14*24*60*60}{secure}'})

    def handle_signup(self, form):
        name=form.get('name','').strip()[:120]; email=form.get('email','').strip().lower()[:180]; password=form.get('password','')
        phone=form.get('phone','').strip()[:32]
        account_type=(form.get('account_type') or '').strip()[:40]
        career=(form.get('career') or '').strip()[:120]; education_level=(form.get('education_level') or '').strip()[:80]
        if account_type not in ACCOUNT_TYPES: account_type=''
        phone_digits=re.sub(r'\D','',phone)
        invalid_phone = bool(phone) and (not re.fullmatch(r'[+\d\s().-]+',phone) or not 7 <= len(phone_digits) <= 16)
        if (len(name)<2 or not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',email)
                or len(password)<8 or len(password)>256 or invalid_phone):
            return self.send_html(render_auth('signup','Please provide your name, a valid email and a password of at least 8 characters. If you enter a phone number, it must be valid.'),400)
        salt, hashed=hash_password(password)
        try:
            with db() as conn:
                cur=conn.execute("""INSERT INTO users(name,email,password_hash,salt,role,email_verified,admin_approved,phone,created_at,account_type,career,education_level)
                    VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",(name,email,hashed,salt,'student',0,0,phone,now_iso(),account_type,career,education_level))
                user_id=cur.lastrowid
        except DB_INTEGRITY_ERRORS:
            return self.send_html(render_auth('signup','That email already has an account.'),409)
        proof = 'code' if selected_email_provider() == 'brevo' else 'link'
        if EMAIL_ENABLED:
            try:
                send_verification_email(user_id,email,name)
                action = 'follow the instructions to enter your code' if proof == 'code' else 'open the link'
                return self.send_html(render_notice('Check your email',f'Your account was created and a verification email was requested. Check your inbox and spam folder, then {action}. If it does not arrive, ask the owner to grant access.'))
            except Exception:
                print('Verification delivery failed; account remains unverified.',file=sys.stderr)
        return self.send_html(render_notice('Account awaiting access',f'Your account was created, but a verification email could not be sent. Your account is not yet verified. Ask the owner to grant access, or try signing in later for a new {proof}.'))

    def handle_login(self, form):
        email=form.get('email','').strip().lower(); password=form.get('password','')
        with db() as conn: user=conn.execute('SELECT * FROM users WHERE email=?',(email,)).fetchone()
        if not user or not verify_password(password,user['salt'],user['password_hash']):
            return self.send_html(render_auth('login','Incorrect email or password.'),401)
        if user['banned']:
            return self.send_html(render_auth('login','This account is blocked. Contact the owner for a review.'),403)
        if not user['email_verified'] and not user['admin_approved']:
            sent=False
            if EMAIL_ENABLED:
                try: send_verification_email(user['id'],user['email'],user['name']); sent=True
                except Exception: print('Verification email request failed.',file=sys.stderr)
            proof = 'code' if selected_email_provider() == 'brevo' else 'link'
            msg = (f'Please verify your email. A new {proof} was requested; check your inbox and spam, or ask the owner to grant access.' if sent else
                   'Please verify your email or ask the owner to grant access. Email delivery is currently unavailable.')
            return self.send_html(render_auth('login',msg),403)
        nxt=(form.get('next') or '').strip()
        if not (nxt.startswith('/') and not nxt.startswith('//') and '\\' not in nxt and not any(ord(c)<32 for c in nxt)):
            nxt='/dashboard'
        return self.create_session_and_redirect(email,nxt,(user['salt'],user['password_hash']))
    def handle_account_name(self, user, form):
        name=form.get("name","").strip()[:120]
        if len(name) < 2:
            return self.send_html(render_account(user, "Name is too short."), 400)
        with db() as conn:
            conn.execute("UPDATE users SET name=? WHERE id=?", (name, user["id"]))
        fresh=self.current_user()
        return self.send_html(render_account(fresh, "Account name updated."))
    def handle_account_password(self, user, form):
        current=form.get("current_password",""); new=form.get("new_password","")
        if len(new) < 8:
            return self.send_html(render_account(user, "New password must be at least 8 characters."), 400)
        with db() as conn:
            conn.execute('BEGIN IMMEDIATE')
            row=conn.execute("SELECT * FROM users WHERE id=?", (user["id"],)).fetchone()
            if not row or not verify_password(current, row["salt"], row["password_hash"]):
                return self.send_html(render_account(user, "Current password is incorrect."), 400)
            salt, hashed=hash_password(new)
            conn.execute("UPDATE users SET salt=?, password_hash=? WHERE id=?", (salt, hashed, user["id"]))
            # Keep current session, remove other sessions for safety.
            morsel=self.parse_cookies().get(SESSION_COOKIE)
            current_hash=token_hash(morsel.value) if morsel else ""
            conn.execute("DELETE FROM sessions WHERE user_id=? AND token_hash<>?", (user["id"], current_hash))
        return self.send_html(render_account(user, "Password updated."))
    def handle_profile_photo(self, user):
        if not user: return self.send_json({"ok":False,"error":"Login required"}, 401)
        if not self.verify_csrf(user): return self.send_json({"ok":False,"error":"CSRF check failed"}, 403)
        if not self.valid_upload_length(): return
        try:
            payload=json.loads(self.read_body().decode())
            filename=slugify_filename(payload.get("filename","profile.jpg"))
            mime=str(payload.get("mime") or mimetypes.guess_type(filename)[0] or "image/jpeg")[:120]
            data=payload.get("data","")
            data=data.split(",",1)[1] if "," in data else data
            content=base64.b64decode(data, validate=True)
        except Exception:
            return self.send_json({"ok":False,"error":"Invalid image"}, 400)
        signatures = {'image/jpeg':(b'\xff\xd8\xff','.jpg'), 'image/png':(b'\x89PNG\r\n\x1a\n','.png'),
                      'image/gif':(b'GIF8','.gif'), 'image/webp':(b'RIFF','.webp')}
        if mime not in signatures or not content.startswith(signatures[mime][0]) or (mime=='image/webp' and content[8:12] != b'WEBP'):
            return self.send_json({'ok':False,'error':'Choose a valid JPG, PNG, GIF or WebP image.'},400)
        if len(content) > MAX_PROFILE_UPLOAD_BYTES:
            return self.send_json({"ok":False,"error":"Profile photo max is 10 MB"}, 400)
        ext=signatures[mime][1]
        filename=f"user-{user['id']}-{secrets.token_hex(8)}{ext}"
        key='profiles/'+filename; url='/uploads/profiles/'+filename
        try:
            remote=reserve_and_upload(key, content, mime)
        except private_storage.StorageError:
            return self.send_json({'ok':False,'error':'Private storage is unavailable. Please try again.'},503)
        with db() as conn:
            conn.execute('BEGIN IMMEDIATE')
            if not conn.execute('SELECT 1 FROM users WHERE id=?',(user['id'],)).fetchone():
                return self.send_json({'ok':False,'error':'Account no longer exists.'},404)
            retire_cloud_media(conn, 'owner_id=? AND project_id IS NULL AND storage_key<>?', (user['id'],key))
            conn.execute('INSERT INTO media_objects(storage_key,owner_id,project_id,mime,data,created_at) VALUES(?,?,NULL,?,?,?)',
                         (key,user['id'],mime,b'' if remote else content,now_iso()))
            if remote: link_cloud_object(conn, 'media', key, key, len(content))
            conn.execute("UPDATE users SET profile_photo_url=? WHERE id=?", (url, user["id"]))
            conn.execute("DELETE FROM media_objects WHERE owner_id=? AND project_id IS NULL AND storage_key<>?",(user['id'],key))
        return self.send_json({"ok":True,"url":url})
    def handle_project_save(self, user, form):
        title=form.get('title','').strip()[:160]; category=form.get('category','').strip()[:80]
        summary=form.get('summary','').strip()[:600]; details=form.get('details','').strip()[:10000]
        if not all((title,category,summary,details)):
            return self.send_html(render_notice('Project details needed','Please fill in the title, category, summary and description.',user),400)
        requested=form.get('status') == 'public'
        status='pending_review' if requested else 'draft'
        goal=parse_amount(form.get('goal_amount') or '0',minimum=Decimal('0'))
        price=parse_amount(form.get('price') or '0',minimum=Decimal('0'))
        if goal is None or price is None:
            return self.send_html(render_notice('Invalid amount','Enter non-negative amounts with at most two decimal places.',user),400)
        if requested and (len(summary)<40 or len(details)<120):
            return self.send_html(render_notice('More detail needed','Before requesting review, use at least 40 characters in your summary and 120 in your description. Explain the problem, solution and funding plans.',user),400)
        pid=form.get('project_id','').strip()
        with db() as conn:
            if pid:
                if not pid.isdigit() or not conn.execute('SELECT id FROM projects WHERE id=? AND user_id=?',(int(pid),user['id'])).fetchone():
                    return self.send_html(render_notice('Project not found','Only the project owner can edit this project.',user),404)
                conn.execute("UPDATE projects SET title=?,category=?,summary=?,details=?,goal_amount=?,price=?,status=?,updated_at=?,review_version=review_version+1 WHERE id=? AND user_id=?",(title,category,summary,details,goal,price,status,now_iso(),int(pid),user['id']))
                project_id=int(pid)
            else:
                cur=conn.execute("INSERT INTO projects(user_id,title,category,summary,details,goal_amount,price,status,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?)",(user['id'],title,category,summary,details,goal,price,status,now_iso(),now_iso()))
                project_id=cur.lastrowid
        return self.redirect(f'/workspace?edit={project_id}')

    def _moderate_message(self, conn, user, pid, text):
        names=_registered_names(conn)
        row=conn.execute("SELECT value FROM settings WHERE key='message_blocked_phrases'").fetchone()
        blocked=(row['value'].splitlines() if row else [])
        reason=message_violation(text,names,blocked)
        if not reason: return ''
        conn.execute('INSERT INTO message_incidents(user_id,project_id,raw_text,reason,created_at) VALUES(?,?,?,?,?)',(user['id'],pid,text,reason,now_iso()))
        if not is_admin(user):
            conn.execute('UPDATE users SET banned=1,ban_reason=? WHERE id=?',(reason,user['id']))
            conn.execute('DELETE FROM sessions WHERE user_id=?',(user['id'],))
        return reason

    def handle_project_message(self, user, form):
        if not self.verify_csrf(user,form): return self.send_html(render_notice('Security check failed','Please reload the page and try again.',user),403)
        pid=form.get('project_id',''); message=form.get('message','').strip()[:1200]
        if not pid.isdigit() or len(message)<10:
            return self.send_html(render_notice('Message too short','Write at least 10 characters without sharing personal details.',user),400)
        with db() as conn:
            conn.execute('BEGIN IMMEDIATE')
            project=conn.execute("SELECT id FROM projects WHERE id=? AND status='public'",(int(pid),)).fetchone()
            if not project: return self.redirect('/marketplace')
            reason=self._moderate_message(conn,user,int(pid),message)
            if not reason:
                conn.execute("INSERT INTO project_messages(project_id,user_id,name,email,message,created_at,status) VALUES(?,?,?,?,?,?,?)",(int(pid),user['id'],'Community member','',message,now_iso(),'visible'))
        if reason:
            explanation=('Your message was removed. Your account has been blocked for owner review; contact the helpline to appeal.' if not is_admin(user) else 'Your message was removed for owner review. The owner account is not blocked.')
            return self.send_html(render_notice('Message removed',explanation),403)
        return self.redirect(f'/project?id={pid}#project-chat')

    def handle_pledge(self, user, form):
        if not self.verify_csrf(user,form): return self.send_html(render_notice('Security check failed','Please reload and try again.',user),403)
        pid=form.get('project_id',''); amount=parse_amount(form.get('amount',''))
        link=owner_payment_url()
        if not link: return self.send_html(render_notice('Funding unavailable','The owner has not configured a payment link yet.',user),503)
        if not pid.isdigit() or amount is None or form.get('provider','owner_checkout') not in ('','owner_checkout'):
            return self.send_html(render_notice('Invalid support request','Choose a valid project and amount.',user),400)
        raw_message=(form.get('message') or '').strip()[:600]
        with db() as conn:
            conn.execute('BEGIN IMMEDIATE')
            project=conn.execute("SELECT id FROM projects WHERE id=? AND status='public'",(int(pid),)).fetchone()
            if not project: return self.redirect('/marketplace')
            reason=self._moderate_message(conn,user,int(pid),raw_message) if raw_message else ''
            if not reason:
                cur=conn.execute("""INSERT INTO pledges(project_id,user_id,name,email,amount,message,status,created_at,platform_fee,creator_amount)
                    VALUES(?,?,?,?,?,?,?,?,?,?)""",(int(pid),user['id'],user['name'],user['email'],amount,'','payment_pending',now_iso(),0,0))
                pledge_id=cur.lastrowid
                ref=f"70S-{pledge_id}-{secrets.token_hex(4).upper()}"
                conn.execute("INSERT INTO payments(pledge_id,provider,reference,status,checkout_url,created_at) VALUES(?,?,?,?,?,?)",(pledge_id,'owner_link',ref,'pending',link,now_iso()))
        if reason:
            return self.send_html(render_notice('Message removed', 'The message was removed for owner review.' if is_admin(user) else 'The message was removed and the account is blocked for owner review. Contact the helpline to appeal.'),403)
        return self.redirect(f'/payment/start?pledge_id={pledge_id}')

    def handle_admin_slide_add(self, user):
        # Check authorization before reading the body and cap it before buffering.
        try:
            length=int(self.headers.get('Content-Length','0'))
        except ValueError:
            length=0
        if length <= 0 or length > MAX_SLIDE_REQUEST_BYTES:
            return self.send_html(render_admin(user,'Choose a photo no larger than 8 MB.',msg_kind='error'),413)
        content_type=self.headers.get('Content-Type','')
        if len(content_type)>512 or not content_type.lower().startswith('multipart/form-data;'):
            return self.send_html(render_admin(user,'Choose a photo using the upload form.',msg_kind='error'),400)
        try:
            prefix=('Content-Type: '+content_type+'\r\nMIME-Version: 1.0\r\n\r\n').encode('ascii')
            message=BytesParser(policy=policy.default).parsebytes(prefix+self.rfile.read(length))
            if not message.is_multipart(): raise ValueError('Missing form fields')
            fields={}; photo_data=None
            parts=list(message.iter_parts())
            if len(parts)>3: raise ValueError('Too many fields')
            for part in parts:
                if part.get_content_disposition() != 'form-data': raise ValueError('Invalid field')
                name=part.get_param('name',header='content-disposition')
                payload=part.get_payload(decode=True)
                if not isinstance(payload,bytes): raise ValueError('Invalid content')
                if name == 'photo' and photo_data is None and part.get_filename():
                    photo_data=payload
                elif name in ('csrf','caption') and name not in fields and len(payload)<=1024:
                    fields[name]=payload.decode('utf-8')
                else:
                    raise ValueError('Invalid or duplicate field')
            if photo_data is None: raise ValueError('Missing photo')
        except Exception:
            return self.send_html(render_admin(user,'Could not read the upload. Choose a JPEG, PNG or WebP photo.',msg_kind='error'),400)
        if not self.verify_csrf(user,fields):
            return self.send_html(page_shell('Security check failed',"<section class='panel-section'>CSRF check failed.</section>",user),403)
        caption=fields.get('caption','').strip()
        if len(caption)>160:
            return self.send_html(render_admin(user,'Photo descriptions must be 160 characters or fewer.',msg_kind='error'),400)
        try:
            cleaned=normalize_slide_photo(photo_data)
        except ValueError as exc:
            return self.send_html(render_admin(user,str(exc),msg_kind='error'),400)
        key='slides/'+secrets.token_hex(16)+'.jpg'
        try:
            remote=reserve_and_upload(key, cleaned, 'image/jpeg')
        except private_storage.StorageError:
            return self.send_html(render_admin(user,'Private storage is unavailable. Please try again.',msg_kind='error'),503)
        problem=''
        with db() as conn:
            conn.execute('BEGIN IMMEDIATE')
            counts=conn.execute("""SELECT COUNT(*) n, COALESCE(SUM(COALESCE(l.object_size,length(p.data),0)),0) used,
                COALESCE(MIN(p.position),0) first FROM slideshow_photos p LEFT JOIN cloud_object_links l
                ON l.kind='slide' AND l.record_key=CAST(p.id AS TEXT)""").fetchone()
            if counts['n'] >= MAX_SLIDES:
                problem=f'The slideshow is limited to {MAX_SLIDES} photos. Remove one first.'
            elif counts['used']+len(cleaned) > MAX_SLIDE_STORAGE_BYTES:
                problem='Slideshow storage is full. Remove photos before adding another.'
            else:
                cur=conn.execute("INSERT INTO slideshow_photos(bundled_path,data,caption,position,created_at) VALUES('',?,?,?,?)",
                                 (b'' if remote else cleaned,caption,counts['first']-1,now_iso()))
                if remote: link_cloud_object(conn, 'slide', str(cur.lastrowid), key, len(cleaned))
        if problem: return self.send_html(render_admin(user,problem,msg_kind='error'),400)
        return self.redirect('/admin?slide_result=added#slideshow-settings')

    def handle_admin_slide_remove(self, user, form):
        photo_id=form.get('photo_id','')
        if not photo_id.isdigit() or len(photo_id)>18:
            return self.send_html(render_admin(user,'Invalid photo.',msg_kind='error'),400)
        with db() as conn:
            conn.execute('BEGIN IMMEDIATE')
            if conn.execute('SELECT 1 FROM slideshow_photos WHERE id=?',(int(photo_id),)).fetchone():
                retire_cloud_link(conn, 'slide', str(int(photo_id)))
            removed=conn.execute('DELETE FROM slideshow_photos WHERE id=?',(int(photo_id),)).rowcount
        if not removed: return self.send_html(render_admin(user,'Photo not found.',msg_kind='error'),404)
        return self.redirect('/admin?slide_result=removed#slideshow-settings')

    def handle_admin_check_opportunity(self, user, form):
        oid = form.get('opportunity_id', '')
        deadline = (form.get('deadline') or '').strip()
        url = (form.get('url') or '').strip()
        summary = (form.get('summary') or '').strip()
        availability = form.get('availability', '')
        revision = form.get('revision', '')
        query = {'q': [(form.get('return_q') or '')[:120]], 'page': [(form.get('return_page') or '1')[:10]]}
        error = ''
        if (not re.fullmatch(r'[0-9]{1,18}', oid) or not re.fullmatch(r'[a-f0-9]{64}', revision) or
            not deadline or len(deadline) > 80 or any(ord(c) < 32 for c in deadline) or
            not summary or len(summary) > 4000 or not external_http_link(url) or
            availability not in ('unknown','open','closed') or form.get('confirmed') != '1'):
            return self.send_html(render_admin_opportunities(user, query, 'Review the official page, complete the fields and confirm your check.', 'error'),400)
        with db() as conn:
            conn.execute('BEGIN IMMEDIATE')
            row = conn.execute('SELECT * FROM opportunities WHERE id=?', (int(oid),)).fetchone()
            if not row:
                error = 'That listing no longer exists.'
            elif not secrets.compare_digest(opportunity_revision(row), revision):
                error = 'This listing changed during your review. Reload it and check the current details again.'
            else:
                edited = dict(row); edited.update(deadline=deadline, url=url, summary=summary)
                cur = conn.execute("""UPDATE opportunities SET deadline=?,url=?,summary=?,auto_description=?
                    WHERE id=? AND deadline=? AND url=? AND summary=?""",
                    (deadline, url, summary, make_auto_description(edited), int(oid), row['deadline'], row['url'], row['summary']))
                if cur.rowcount != 1:
                    error = 'This listing changed during your review. Reload it and check the current details again.'
                else:
                    conn.execute("""INSERT INTO opportunity_checks(opportunity_id,checked_at,checked_by,availability,deadline_snapshot,url_snapshot)
                        VALUES(?,?,?,?,?,?) ON CONFLICT(opportunity_id) DO UPDATE SET checked_at=excluded.checked_at,
                        checked_by=excluded.checked_by,availability=excluded.availability,
                        deadline_snapshot=excluded.deadline_snapshot,url_snapshot=excluded.url_snapshot""",
                        (int(oid), now_iso(), user['id'], availability, deadline, url))
        if error:
            return self.send_html(render_admin_opportunities(user, query, error, 'error'),409 if row else 404)
        return self.redirect('/admin/opportunities?' + urlencode({'q': query['q'][0], 'page': query['page'][0], 'checked': '1'}))

    def handle_admin_story_add(self, user, form):
        story = (form.get('story') or '').strip()
        if not 20 <= len(story) <= 600 or form.get('verified') != '1' or form.get('consent') != '1':
            return self.send_html(render_admin(user, 'Write a short story and confirm both accuracy and permission before publishing.', msg_kind='error'),400)
        with db() as conn:
            conn.execute('BEGIN IMMEDIATE')
            reason = message_violation(story, _registered_names(conn))
            count = conn.execute('SELECT COUNT(*) AS n FROM success_stories').fetchone()['n']
            if not reason and count < 20:
                conn.execute('INSERT INTO success_stories(id,story,created_at,created_by,consent_attested,verified_attested) VALUES(?,?,?,?,1,1)',
                             (secrets.token_hex(16), story, now_iso(), user['id']))
        if reason:
            return self.send_html(render_admin(user, 'Remove names, contact details, links or unsafe content before publishing. Check for other identifying details too.', msg_kind='error'),400)
        if count >= 20:
            return self.send_html(render_admin(user, 'The story section can hold 20 stories. Remove one before adding another.', msg_kind='error'),400)
        return self.redirect('/admin?story_result=added#student-stories-admin')

    def handle_admin_story_delete(self, user, form):
        sid = form.get('story_id', '')
        if not re.fullmatch(r'[a-f0-9]{32}', sid):
            return self.send_html(render_admin(user, 'Invalid story.', msg_kind='error'),400)
        with db() as conn:
            removed = conn.execute('DELETE FROM success_stories WHERE id=?', (sid,)).rowcount
        if not removed: return self.send_html(render_admin(user, 'Story not found.', msg_kind='error'),404)
        return self.redirect('/admin?story_result=removed#student-stories-admin')

    def handle_tracker_update(self, user, form):
        oid = form.get('opportunity_id', '')
        status = form.get('status', '')
        reminder = form.get('reminder_days', '')
        if not re.fullmatch(r'[0-9]{1,18}', oid) or status not in TRACKER_STATUSES or reminder not in ('0','1','3','7','14'):
            return self.send_html(render_notice('Invalid tracker update','Choose a listed status and reminder option.',user),400)
        with db() as conn:
            conn.execute('BEGIN IMMEDIATE')
            exists = conn.execute('SELECT 1 FROM bookmarks WHERE user_id=? AND opportunity_id=?', (user['id'], int(oid))).fetchone()
            if exists:
                conn.execute("""INSERT INTO application_tracker(user_id,opportunity_id,status,reminder_days,updated_at)
                    VALUES(?,?,?,?,?) ON CONFLICT(user_id,opportunity_id) DO UPDATE SET
                    status=excluded.status,reminder_days=excluded.reminder_days,updated_at=excluded.updated_at""",
                    (user['id'], int(oid), status, int(reminder), now_iso()))
        if not exists:
            return self.send_html(render_notice('Saved item not found','Save this item to your account before tracking it.',user),404)
        return self.redirect('/tracker?updated=1')

    def handle_admin_add_opportunity(self, user, form):
        fields = {k: form.get(k, "").strip() for k in ["type","title","provider","country","level","deadline","url","summary","tags"]}
        if not all(fields[k] for k in ["type","title","provider","country","level","deadline","url","summary"]) or not external_http_link(fields['url']):
            return self.send_html(render_admin(user, "Complete all required opportunity fields and use an ordinary public HTTP or HTTPS link."), 400)
        try:
            with db() as conn:
                conn.execute("""INSERT INTO opportunities(type,title,provider,country,level,deadline,url,summary,tags,source,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)""", (fields["type"],fields["title"],fields["provider"],fields["country"],fields["level"],fields["deadline"],fields["url"],fields["summary"],fields["tags"],"Admin posted",now_iso()))
        except DB_INTEGRITY_ERRORS:
            return self.send_html(render_admin(user, "That opportunity title already exists."), 409)
        return self.send_html(render_admin(user, "Opportunity posted successfully."))
    def handle_admin_project_action(self, user, form):
        pid=form.get('project_id',''); action=form.get('action','')
        if not pid.isdigit() or action not in ('approve','reject','draft','delete'):
            return self.send_html(render_admin(user,'Invalid project action.'),400)
        with db() as conn:
            project=conn.execute('SELECT * FROM projects WHERE id=?',(int(pid),)).fetchone()
        if not project: return self.send_html(render_admin(user,'Project not found.'),404)
        if action=='approve' and (project['status']!='pending_review' or form.get('confirmed')!='1' or not form.get('review_version','').isdigit()):
            return self.send_html(render_admin(user,'Approve only a pending project after confirming that you reviewed its text and every uploaded file.'),400)
        try:
            with db() as conn:
                if action=='delete':
                    conn.execute('BEGIN IMMEDIATE')
                    retire_cloud_media(conn, 'project_id=?', (int(pid),))
                    conn.execute('DELETE FROM projects WHERE id=?',(int(pid),))
                else:
                    status={'approve':'public','reject':'rejected','draft':'draft'}[action]
                    # Check pending status in the same update, to avoid approving an edit made during review.
                    if action=='approve':
                        cur=conn.execute("UPDATE projects SET status='public',updated_at=? WHERE id=? AND status='pending_review' AND review_version=?",(now_iso(),int(pid),int(form['review_version'])))
                        if cur.rowcount!=1: raise ValueError('Project changed during review; please review it again.')
                    else: conn.execute('UPDATE projects SET status=?,updated_at=? WHERE id=?',(status,now_iso(),int(pid)))
                    conn.execute('INSERT INTO moderation_logs(project_id,admin_id,action,note,created_at) VALUES(?,?,?,?,?)',(int(pid),user['id'],action,(form.get('note') or '')[:300],now_iso()))
        except (DB_INTEGRITY_ERRORS + (ValueError,)) as ex:
            return self.send_html(render_admin(user,f'Could not complete project action: {str(ex)[:120]}'),400)
        return self.send_html(render_admin(user,f'Project {action} action completed.'))

    def handle_admin_user_role(self, user, form):
        uid=form.get("user_id",""); role=form.get("role","")
        if not uid.isdigit() or role not in ("student","maker","moderator") or role == "admin":
            return self.send_html(render_admin(user, "Invalid role update. Admin role is reserved for the owner account only."), 400)
        with db() as conn:
            target=conn.execute("SELECT email FROM users WHERE id=?", (int(uid),)).fetchone()
            if not target or target["email"].lower() == OWNER_ADMIN_EMAIL:
                return self.send_html(render_admin(user, "Owner admin role cannot be changed."), 400)
            conn.execute("UPDATE users SET role=? WHERE id=?", (role, int(uid)))
        return self.send_html(render_admin(user, "User role updated."))
    def handle_admin_user_action(self, user, form):
        uid=form.get('user_id',''); action=form.get('action','')
        if not uid.isdigit() or action not in ('grant','revoke','ban','unban','reset','delete'):
            return self.send_html(render_admin(user,'Invalid user action.'),400)
        message=''; status=200
        try:
            with db() as conn:
                # Serialize access changes with OAuth and password session issuance.
                conn.execute('BEGIN IMMEDIATE')
                target=conn.execute('SELECT id,email,email_verified FROM users WHERE id=?',(int(uid),)).fetchone()
                if not target:
                    message, status = 'User not found.', 404
                elif target['email'].lower()==OWNER_ADMIN_EMAIL and action in ('revoke','ban','delete'):
                    message, status = 'The owner account cannot be blocked, revoked or deleted.', 400
                elif action=='grant':
                    conn.execute('UPDATE users SET admin_approved=1 WHERE id=?',(int(uid),))
                    message='Access granted; email verification status was not changed.'
                elif action=='revoke':
                    conn.execute('UPDATE users SET admin_approved=0 WHERE id=?',(int(uid),))
                    if not target['email_verified']: conn.execute('DELETE FROM sessions WHERE user_id=?',(int(uid),))
                    message=('Manual grant removed. Verified email or a Google-created account may still allow sign-in. '
                             'Use Block to stop all sign-ins.')
                elif action=='ban':
                    conn.execute("UPDATE users SET banned=1,ban_reason='Blocked by owner' WHERE id=?",(int(uid),))
                    conn.execute('DELETE FROM sessions WHERE user_id=?',(int(uid),)); message='User blocked and sessions ended.'
                elif action=='unban':
                    conn.execute("UPDATE users SET banned=0,ban_reason='' WHERE id=?",(int(uid),)); message='User unblocked. Their normal sign-in and access requirements still apply.'
                elif action=='reset':
                    temp='Temp'+secrets.token_urlsafe(10).replace('-','A').replace('_','B')[:12]+'!'
                    salt,hashed=hash_password(temp)
                    conn.execute('UPDATE users SET salt=?,password_hash=? WHERE id=?',(salt,hashed,int(uid)))
                    conn.execute('DELETE FROM sessions WHERE user_id=?',(int(uid),)); message=f"Temporary password for {target['email']}: {temp}"
                elif action=='delete':
                    retire_cloud_media(conn, 'owner_id=?', (int(uid),))
                    conn.execute('DELETE FROM users WHERE id=?',(int(uid),)); message='User deleted.'
        except DB_INTEGRITY_ERRORS:
            return self.send_html(render_admin(user,'This user cannot be deleted while protected financial records remain.'),400)
        return self.send_html(render_admin(user,message),status)

    def handle_opportunity_submission(self, user, form):
        title=(form.get("title") or "").strip()[:200]
        url=(form.get("url") or "").strip()[:500]
        summary=(form.get("summary") or "").strip()[:1200]
        if not title or not summary or not external_http_link(url):
            return self.send_html(render_submit(user, "Please provide a title, summary and an ordinary public HTTP or HTTPS link.", "error"), 400)
        with db() as conn:
            conn.execute("""INSERT INTO opportunity_submissions(user_id,type,title,provider,country,level,deadline,url,summary,tags,status,created_at)
                VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
                (user["id"], (form.get("type") or "Opportunity")[:80], title,
                 (form.get("provider") or "Community")[:160], (form.get("country") or "Global / verify")[:100],
                 (form.get("level") or "Students")[:160], (form.get("deadline") or "See official page")[:80],
                 url, summary, (form.get("tags") or "")[:200], "pending", now_iso()))
        return self.send_html(render_submit(user, "Submitted! The admin will review it before it goes public."))

    def handle_link_submission(self, user, form):
        url = (form.get("url") or "").strip()
        note = (form.get("note") or "").strip()[:600]
        if urlparse(url).scheme not in ("http", "https"):
            return self.send_html(render_submit(user, "Please enter a valid http or https link.", "error"), 400)
        try:
            info = fetch_page_metadata(url)
        except Exception as ex:
            return self.send_html(render_submit(user, f"We couldn't read that link: {str(ex)[:160]}", "error"), 400)
        image_url = info["image"]
        if image_url:
            image_url = urljoin(url, image_url)
            if urlparse(image_url).scheme not in ("http", "https"):
                image_url = ""
        with db() as conn:
            conn.execute("""INSERT INTO opportunity_submissions
                (user_id,type,title,provider,country,level,deadline,url,summary,tags,status,created_at,source_mode,fetched_summary,fetched_image)
                VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (user["id"], info["type"], info["title"], info["site"], "Verify on source",
                 "See official page", info["deadline"], url, info["summary"], "link-submission",
                 "pending", now_iso(), "link", (note + " " + info["summary"])[:900], image_url))
        return self.send_html(render_submit(user,
            f"Link received. We found “{info['title']}” and sent the details to the admin for review."))

    def handle_course_enrol(self, user, form):
        key=(form.get("course_key") or "").strip()[:160]
        kind=(form.get("kind") or "course").strip()[:20]
        if kind == 'exam':
            # Old cached exam buttons never create an enrolment. For a uniquely
            # named exam use the fixed official URL; mixed/old categories return
            # to the directory so the student can choose the correct provider.
            exam = next((item for item in EXAM_PREP if item['title'].casefold() == key.casefold()), None)
            return self.redirect(exam['url'] if exam else '/exams')
        if kind != 'course': kind='course'
        with db() as conn:
            conn.execute("INSERT OR IGNORE INTO course_enrolments(user_id,course_key,kind,created_at) VALUES(?,?,?,?)",
                         (user["id"], key, kind, now_iso()))
        msg="Your interest was recorded. Course pages currently contain topic outlines."
        return self.send_html(render_courses(user, msg))

    def handle_submission_action(self, user, form):
        sid=form.get("submission_id",""); action=form.get("action","")
        if not sid.isdigit() or action not in ("approve","reject"):
            return self.send_html(render_admin(user, "Invalid submission action."), 400)
        if action == "approve" and form.get("confirmed") != "1":
            return self.send_html(render_admin(user, "Please confirm that you checked the official page before publishing."), 400)
        with db() as conn:
            row=conn.execute("SELECT * FROM opportunity_submissions WHERE id=?", (int(sid),)).fetchone()
            if not row: return self.send_html(render_admin(user, "Submission not found."), 404)
            if action == "approve":
                if not external_http_link(row['url']):
                    return self.send_html(render_admin(user, 'An ordinary public organiser URL is required before approval.'),400)
                published_type=(form.get('type') or row['type']).strip()[:80]
                if published_type not in LISTING_TYPES and published_type != row['type']:
                    return self.send_html(render_admin(user, 'Choose a valid listing type.'), 400)
                title=(form.get("title") or row["title"]).strip()[:200]
                provider=(form.get("provider") or row["provider"]).strip()[:160]
                deadline=(form.get("deadline") or row["deadline"]).strip()[:80]
                summary=(form.get("summary") or row["summary"]).strip()[:1200]
                cur=conn.execute("""INSERT OR IGNORE INTO opportunities(type,title,provider,country,level,deadline,url,summary,tags,source,created_at)
                    VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
                    (published_type, title, provider, row["country"], row["level"], deadline,
                     row["url"], summary, row["tags"], "community", now_iso()))
                if cur.rowcount:
                    conn.execute("UPDATE opportunities SET auto_description=? WHERE id=?",
                        (make_auto_description({"type":published_type,"title":title,"provider":provider,
                          "country":row["country"],"level":row["level"],"deadline":deadline,"summary":summary}), cur.lastrowid))
                    # The approval checkbox is a direct owner attestation. No claim
                    # that applications are currently open is inferred from it.
                    conn.execute("""INSERT INTO opportunity_checks(opportunity_id,checked_at,checked_by,availability,deadline_snapshot,url_snapshot)
                        VALUES(?,?,?,'unknown',?,?)""", (cur.lastrowid, now_iso(), user['id'], deadline, row['url']))
                conn.execute("UPDATE opportunity_submissions SET type=?, status='approved', reviewed_at=? WHERE id=?", (published_type, now_iso(), int(sid)))
                message=f"Approved and published: {title}"
            else:
                conn.execute("UPDATE opportunity_submissions SET status='rejected', reviewed_at=? WHERE id=?", (now_iso(), int(sid)))
                message="Submission rejected."
        # Do not send a success response or render stale admin data until the write commits.
        return self.send_html(render_admin(user, message))

    def handle_admin_email_test(self, user):
        """The owner can test the configured transport only to the owner's own mailbox."""
        result = {'status': 'not_configured', 'checked_at': now_iso()}
        if not EMAIL_ENABLED:
            message = ('No email provider is configured. Set up an email API and verified sender in Render.'
                       if selected_email_provider() == 'none' else
                       'The selected email provider is incomplete or invalid. Check its Render settings; no fallback was used.')
            kind = 'error'
        else:
            try:
                send_email(OWNER_ADMIN_EMAIL, '70Scholar account email test',
                           'This is a test email requested from the 70Scholar owner dashboard. '
                           'If you received it, the provider delivered this test to your inbox. '
                           'Messages to other recipients can still be blocked or filtered.')
                result['status'] = 'provider_accepted'
                message = ('The email provider accepted the test request. Check your owner inbox and spam folder. '
                           'Acceptance does not guarantee delivery or show whether the sending domain is verified.')
                kind = 'success'
            except urllib.error.HTTPError as ex:
                code = int(ex.code) if isinstance(ex.code, int) else 0
                result.update(status='provider_rejected', http_status=code)
                message = (f'The email provider rejected the test (HTTP {code}). '
                           'Check the provider key, region, verified sender and provider delivery logs.')
                kind = 'error'
            except Exception:
                result['status'] = 'failed'
                message = ('The test could not be sent. Check the email provider configuration, '
                           'network access and Render logs; no password or key should be shared in chat.')
                kind = 'error'
        try:
            # No recipient, message, credentials, token, URL or raw exception is stored.
            set_setting('system_email_last_test_v1', json.dumps(result, sort_keys=True))
        except Exception:
            print('Email-test status could not be recorded.', file=sys.stderr)
        return self.send_html(render_admin(user, message, msg_kind=kind))

    def handle_admin_delete_opportunity(self, user, form):
        oid=form.get("opportunity_id","")
        if oid.isdigit():
            with db() as conn:
                conn.execute("DELETE FROM opportunities WHERE id=?", (int(oid),))
        return self.send_html(render_admin(user, "Opportunity deleted."))
    def handle_payment_settings(self, user, form):
        link=(form.get('owner_payment_link') or '').strip()
        if link:
            try:
                u=urlparse(link)
                valid=(u.scheme=='https' and bool(u.hostname) and not u.username and not u.password and len(link)<=1000 and not any(ord(c)<32 or c.isspace() for c in link))
            except Exception: valid=False
            if not valid: return self.send_html(render_admin(user,'Enter a valid HTTPS payment URL with no embedded credentials, or leave it empty to disable funding.'),400)
        set_setting('owner_payment_link',link)
        return self.send_html(render_admin(user,'Owner payment link saved.' if link else 'Funding link disabled.'))

    def handle_admin_payment_action(self, user, form):
        pledge_id=form.get('pledge_id',''); action=form.get('action','')
        if not pledge_id.isdigit() or action not in ('confirm','cancel'):
            return self.send_html(render_admin(user,'Invalid payment action.'),400)
        if action=='confirm' and form.get('confirmed')!='1':
            return self.send_html(render_admin(user,'Check the payment provider records and confirm your review before marking a payment confirmed.'),400)
        with db() as conn:
            pledge=conn.execute("SELECT * FROM pledges WHERE id=? AND status='payment_pending'",(int(pledge_id),)).fetchone()
            if not pledge: return self.send_html(render_admin(user,'Only pending owner-link payments may be changed.'),400)
            status='paid_confirmed' if action=='confirm' else 'cancelled'
            conn.execute('UPDATE pledges SET status=? WHERE id=?',(status,int(pledge_id)))
            conn.execute("UPDATE payments SET status=? WHERE pledge_id=? AND provider='owner_link'",(status,int(pledge_id)))
        return self.send_html(render_admin(user,'Payment manually confirmed from owner records.' if action=='confirm' else 'Support request cancelled.'))

    def handle_admin_disbursement(self, user, form):
        pid=form.get('project_id',''); amount=parse_amount(form.get('amount',''))
        ref=(form.get('reference') or '').strip()[:160]; note=(form.get('note') or '').strip()[:400]
        if not pid.isdigit() or amount is None or not ref or form.get('confirmed')!='1':
            return self.send_html(render_admin(user,'Enter a project, amount and external transfer reference, and confirm the transfer was already made.'),400)
        with db() as conn:
            conn.execute('BEGIN IMMEDIATE')
            project=conn.execute('SELECT id FROM projects WHERE id=?',(int(pid),)).fetchone()
            confirmed=conn.execute("SELECT COALESCE(SUM(amount),0) AS n FROM pledges WHERE project_id=? AND status='paid_confirmed'",(int(pid),)).fetchone()['n']
            recorded=conn.execute('SELECT COALESCE(SUM(amount),0) AS n FROM disbursements WHERE project_id=?',(int(pid),)).fetchone()['n']
            allowed=bool(project) and Decimal(str(amount)) <= Decimal(str(round(confirmed,2)))-Decimal(str(round(recorded,2)))
            if allowed:
                conn.execute('INSERT INTO disbursements(project_id,amount,reference,note,recorded_by,created_at) VALUES(?,?,?,?,?,?)',(int(pid),amount,ref,note,user['id'],now_iso()))
        if not allowed:
            return self.send_html(render_admin(user,'The project must exist and the recorded amount cannot exceed its remaining owner-confirmed support.'),400)
        return self.send_html(render_admin(user,'External disbursement recorded. 70Scholar did not transfer any money.'))

    def handle_message_settings(self, user, form):
        raw=(form.get('blocked_phrases') or '')[:8000]
        phrases=[]
        for line in raw.splitlines():
            line=' '.join(line.strip().split())[:80]
            if len(line)>=3 and line.casefold() not in [p.casefold() for p in phrases]: phrases.append(line)
            if len(phrases)>=100: break
        set_setting('message_blocked_phrases','\n'.join(phrases))
        return self.send_html(render_admin(user,'Blocked phrases saved. Built-in privacy and harassment checks remain active.'))

    def handle_message_review(self, user, form):
        kind=form.get('kind',''); rid=form.get('record_id',''); action=form.get('action','')
        if not rid.isdigit() or kind not in ('incident','legacy'):
            return self.send_html(render_admin(user,'Invalid moderation record.'),400)
        if kind=='incident':
            if action!='reviewed': return self.send_html(render_admin(user,'Invalid moderation action.'),400)
            with db() as conn:
                cur=conn.execute("UPDATE message_incidents SET status='reviewed',reviewed_at=? WHERE id=? AND status='open'",(now_iso(),int(rid)))
            return self.send_html(render_admin(user,'Incident marked reviewed. Unblock the account separately if appropriate.' if cur.rowcount else 'Incident was not found.'))
        if action not in ('approve','delete'):
            return self.send_html(render_admin(user,'Invalid legacy-message action.'),400)
        error=''
        with db() as conn:
            m=conn.execute("SELECT * FROM project_messages WHERE id=? AND status='legacy_review'",(int(rid),)).fetchone()
            if not m: error='Legacy message not found.'
            elif action=='delete': conn.execute('DELETE FROM project_messages WHERE id=?',(int(rid),))
            else:
                row=conn.execute("SELECT value FROM settings WHERE key='message_blocked_phrases'").fetchone()
                reason=message_violation(m['message'],_registered_names(conn),row['value'].splitlines() if row else [])
                if reason: error='This legacy message still triggers a safety rule. Delete it instead of publishing it.'
                else: conn.execute("UPDATE project_messages SET status='visible',name='Community member',email='' WHERE id=?",(int(rid),))
        if error: return self.send_html(render_admin(user,error),400)
        return self.send_html(render_admin(user,'Legacy message reviewed.'))

    def handle_payment_start(self, user, query):
        pledge_id=query.get('pledge_id',[''])[0]
        if not pledge_id.isdigit(): return self.redirect('/marketplace')
        with db() as conn:
            pledge=conn.execute("""SELECT pl.*,p.title,p.status AS project_status,
                (SELECT reference FROM payments pay WHERE pay.pledge_id=pl.id AND pay.provider='owner_link' ORDER BY id DESC LIMIT 1) AS reference
                FROM pledges pl JOIN projects p ON p.id=pl.project_id WHERE pl.id=? AND pl.user_id=?""",(int(pledge_id),user['id'])).fetchone()
            names=_registered_names(conn)
        if not pledge or not pledge['reference']:
            return self.send_html(render_notice('Support record not found','This support record is not available to this account.',user),404)
        link=owner_payment_url()
        if not link or pledge['project_status'] != 'public':
            return self.send_html(render_notice('Funding unavailable','The payment link or project is unavailable. Contact the owner for help.',user),503)
        title=e(redact_public_text(pledge['title'],names))
        body=f"""<section class='auth-wrap'><div class='auth-card payment-card'><p class='eyebrow eyebrow-dark'>Owner payment</p><h1>Continue to payment.</h1><p>You requested to support <strong>{title}</strong> with <strong>{money(pledge['amount'])}</strong>.</p><p>Your reference: <strong>{e(pledge['reference'])}</strong>. Include it in the provider’s payment note if possible.</p><p class='muted'>The link is configured by the 70Scholar owner. You may need to enter the amount and reference on the provider page. Payment remains pending until the owner checks their records; opening the link does not confirm payment. The owner separately decides any support for the founder.</p><a class='cta-primary full' href='{e(link)}' target='_blank' rel='noopener noreferrer'>Open owner payment link ↗</a><a class='ghost-button full' href='/project?id={pledge['project_id']}'>Back to project</a></div></section>"""
        return self.send_html(page_shell('Owner payment',body,user))

    def handle_payment_success(self, user, query):
        # A browser return or a guessed GET can never verify or change a payment.
        return self.send_html(render_notice('Payment pending','Returning to 70Scholar does not confirm payment. The owner must check the payment provider records.',user))

    def handle_upload(self, user):
        if not self.verify_csrf(user): return self.send_json({'ok':False,'error':'CSRF check failed'},403)
        if not self.valid_upload_length(): return
        try:
            payload=json.loads(self.read_body().decode()); pid=int(payload.get('project_id'))
            filename=slugify_filename(payload.get('filename','upload.bin'))
            mime=str(payload.get('mime') or mimetypes.guess_type(filename)[0] or 'application/octet-stream').lower()[:120]
            if not re.fullmatch(r'[a-z0-9.+-]+/[a-z0-9.+-]+',mime): mime='application/octet-stream'
            data=payload.get('data',''); data=data.split(',',1)[1] if ',' in data else data
            content=base64.b64decode(data,validate=True)
        except Exception: return self.send_json({'ok':False,'error':'Invalid upload'},400)
        if not content: return self.send_json({'ok':False,'error':'Choose a non-empty file.'},400)
        if len(content)>MAX_UPLOAD_BYTES: return self.send_json({'ok':False,'error':'The file exceeds the 10 MB upload limit.'},400)
        # Reject unauthorized uploads before contacting Storage; recheck inside the
        # final transaction in case the project was deleted concurrently.
        with db() as conn:
            if not conn.execute('SELECT 1 FROM projects WHERE id=? AND user_id=?',(pid,user['id'])).fetchone():
                return self.send_json({'ok':False,'error':'Project not found'},404)
        key=f"assets/{pid}-{secrets.token_hex(8)}-{filename}"
        try:
            remote=reserve_and_upload(key, content, mime)
        except private_storage.StorageError:
            return self.send_json({'ok':False,'error':'Private storage is unavailable. Please try again.'},503)
        with db() as conn:
            conn.execute('BEGIN IMMEDIATE')
            project=conn.execute('SELECT id,status FROM projects WHERE id=? AND user_id=?',(pid,user['id'])).fetchone()
            if not project: return self.send_json({'ok':False,'error':'Project not found'},404)
            conn.execute('INSERT INTO media_objects(storage_key,owner_id,project_id,mime,data,created_at) VALUES(?,?,?,?,?,?)',
                         (key,user['id'],pid,mime,b'' if remote else content,now_iso()))
            if remote: link_cloud_object(conn, 'media', key, key, len(content))
            cur=conn.execute('INSERT INTO assets(user_id,project_id,filename,stored_path,external_url,mime,size,created_at) VALUES(?,?,?,?,?,?,?,?)',(user['id'],pid,filename,'db:'+key,'',mime,len(content),now_iso()))
            status='pending_review' if project['status']=='public' else project['status']
            conn.execute('UPDATE projects SET asset_url=?,status=?,updated_at=?,review_version=review_version+1 WHERE id=?',(f'/download?id={cur.lastrowid}',status,now_iso(),pid))
        return self.send_json({'ok':True,'download_url':f'/download?id={cur.lastrowid}','filename':filename,'review_required':status=='pending_review'})

def main():
    global CLOUD_STORAGE
    # On Railway, validate durable DB and public HTTPS configuration before
    # verifying the bucket or touching data. Preserve Render's existing checks.
    validate_railway_deployment()
    # Do not touch the database or open a port if the private bucket is missing,
    # public, or unreachable. Hosted sites must not fall back to temporary files.
    CLOUD_STORAGE = configure_cloud_storage()
    verify_existing_railway_database()
    init_db()
    if background_workers_enabled():
        threading.Thread(target=auto_sync_worker, daemon=True).start()
        if CLOUD_STORAGE is not None:
            threading.Thread(target=storage_cleanup_worker, daemon=True).start()
    else:
        print('Railway background workers are disabled; enable them after the handover.', file=sys.stderr)
    httpd=ThreadingHTTPServer((HOST, PORT), ScholarHandler); print(f"70Scholar running at http://{HOST}:{PORT}", flush=True); httpd.serve_forever()
if __name__ == "__main__": main()
