"""Public, editorial 70Scholar guides and trust information.

These pages do not expose the member-only catalogue, personal records or drafts.
They intentionally contain no unverified opportunity dates or student stories.
"""
from html import escape


def e(value):
    return escape(str(value), quote=True)


GUIDES = {
    '/guides/scholarships': {
        'title': 'How to find and prepare for scholarships',
        'description': 'A practical guide to checking scholarship eligibility, costs, deadlines and application materials.',
        'eyebrow': 'Scholarship guide',
        'intro': 'A scholarship search becomes easier when you know what to check before spending time on an application.',
        'sections': [
            ('Start with eligibility', [
                'Read the organiser’s current requirements for nationality, location, education level, subject and age. Some awards are only for certain universities or courses.',
                'Make a short list of opportunities that fit your situation. If a requirement is unclear, ask the organiser rather than assuming you qualify.',
            ]),
            ('Understand what the funding covers', [
                'Look for the actual award terms: tuition, living costs, travel, insurance and duration. “Fully funded” can mean different things for different programmes.',
                'Check whether there is an application fee, a separate admission application, or any commitment after graduation. Use the official website as the final source.',
            ]),
            ('Prepare your application', [
                'Gather the documents requested by the organiser, such as academic records, identification, a personal statement or references. Requirements vary.',
                'Give teachers and referees enough time, and write your own truthful answers. Review every form before submitting it.',
            ]),
            ('Check the deadline and protect your information', [
                'Confirm the closing date, exact time and time zone on the official page; a date shown elsewhere may have changed.',
                'Be careful with anyone promising a guaranteed scholarship or asking for your password, verification code or unofficial payment.',
            ]),
        ],
        'cta': 'Browse scholarships after signing in',
        'href': '/opportunities',
    },
    '/guides/competitions': {
        'title': 'How to enter student competitions',
        'description': 'Learn how to check eligibility, rules, deadlines and costs for international student competitions.',
        'eyebrow': 'Competition guide',
        'intro': 'Competitions and olympiads can help you practise a subject, meet other learners and share your ideas. Each organiser has different rules.',
        'sections': [
            ('Check who can enter', [
                'Read the current rules for age, school or university level, country, team size and whether a teacher or school must nominate you.',
                'Some contests have local qualifying rounds before international stages. Check the official organiser’s route for your country.',
            ]),
            ('Understand the format and costs', [
                'Look for the subjects, assessment format, language, whether the contest is online or in person, and the materials participants may use.',
                'Check registration, travel and participation costs and any available support. Never assume an event is free without checking.',
            ]),
            ('Plan your preparation', [
                'Use the official syllabus, sample questions or judging criteria when they are available. Make a realistic practice plan and leave time to ask a teacher or mentor for feedback.',
                'Follow the competition’s academic-integrity rules and submit your own work.',
            ]),
            ('Confirm the details before applying', [
                'Dates and eligibility may change. Verify the deadline, exact time and time zone on the organiser’s current page before you register.',
                'Keep passwords, codes and personal contact information out of public messages.',
            ]),
        ],
        'cta': 'Browse competitions after signing in',
        'href': '/competitions',
    },
    '/guides/applications': {
        'title': 'A practical student application checklist',
        'description': 'Organise documents, references, personal statements and deadlines for student applications.',
        'eyebrow': 'Application checklist',
        'intro': 'A simple plan can make applying for a scholarship, programme or competition less overwhelming.',
        'sections': [
            ('Make a list of requirements', [
                'For each application, note the official link, eligibility rules, deadline, requested documents and any fees. Some programmes require more than one application.',
                'Confirm every detail with the organiser; requirements can change between application cycles.',
            ]),
            ('Collect documents safely', [
                'Request transcripts and references early. Check whether copies, translations or a particular file format are required.',
                'Keep documents and identifying information in a private place. Share them only with trusted people and through the official application process.',
            ]),
            ('Tell your own story', [
                'Answer the actual prompt, use your own voice and give honest examples of your learning, interests and goals. Avoid claims you cannot support.',
                'Ask someone you trust to read your draft and give feedback, while keeping responsibility for the final work yourself.',
            ]),
            ('Review and submit', [
                'Check names, dates and attachments against the instructions. Allow time for technical problems and note the exact deadline and time zone.',
                'After submitting, save any official confirmation privately and check the organiser’s instructions for updates or interviews.',
            ]),
        ],
        'cta': 'Explore opportunities after signing in',
        'href': '/opportunities',
    },
}
PUBLIC_CONTENT_PATHS = ('/guides', *GUIDES.keys(), '/trust')


def guide_card(path, guide):
    return (f'<a class="resource-card" href="{e(path)}"><span class="resource-label">{e(guide["eyebrow"])}</span>'
            f'<h3>{e(guide["title"])}</h3><p>{e(guide["description"])}</p>'
            '<span class="resource-link">Read the guide <span aria-hidden="true">→</span></span></a>')


def render_home_resources():
    cards = ''.join(guide_card(path, guide) for path, guide in GUIDES.items())
    return (f'<section class="resources-section" id="student-guides"><div class="resources-inner">'
            '<p class="eyebrow eyebrow-dark">Start here</p><h2>Practical guides for your next step.</h2>'
            '<p class="resources-intro">Explore advice for scholarships, competitions and applications. The guides are open to everyone.</p>'
            f'<div class="resources-grid">{cards}</div>'
            '<a class="resource-all" href="/guides">Explore all student guides <span aria-hidden="true">→</span></a>'
            '</div></section>')


def render_guides_index():
    cards = ''.join(guide_card(path, guide) for path, guide in GUIDES.items())
    return (f'<section class="page-hero compact"><p class="eyebrow">70Scholar resources</p>'
            '<h1>Student guides for the next step.</h1>'
            '<p>Free practical guidance for searching, preparing and applying. Check official sources for current requirements.</p></section>'
            f'<section class="panel-section guide-index"><div class="resources-grid">{cards}</div>'
            '<div class="guide-next"><h2>Ready to explore?</h2><p>Sign in to browse the member-only opportunities and competitions.</p>'
            '<a class="cta-primary slim" href="/signup">Create an account</a> '
            '<a class="ghost-button slim" href="/login">Log in</a></div></section>')


def render_guide(path):
    guide = GUIDES[path]
    sections = []
    for heading, paragraphs in guide['sections']:
        content = ''.join(f'<p>{e(p)}</p>' for p in paragraphs)
        sections.append(f'<section class="guide-chapter"><h2>{e(heading)}</h2>{content}</section>')
    return (f'<section class="page-hero compact"><p class="eyebrow">{e(guide["eyebrow"])}</p>'
            f'<h1>{e(guide["title"])}</h1><p>{e(guide["intro"])}</p></section>'
            '<article class="panel-section guide-article"><p class="guide-breadcrumb"><a href="/guides">← All student guides</a></p>'
            + ''.join(sections) +
            '<aside class="guide-next"><h2>Your next step</h2>'
            '<p>Browse member-only listings on 70Scholar, then verify dates, eligibility and costs on the organiser’s official page.</p>'
            f'<a class="cta-primary slim" href="{e(guide["href"])}">{e(guide["cta"])} <span aria-hidden="true">→</span></a>'
            '</aside></article>')


def render_trust(stories_html):
    return ('''<section class="page-hero compact"><p class="eyebrow">How 70Scholar works</p>
      <h1>Privacy, review and trust.</h1><p>Know how your information, submissions and project support are handled.</p></section>
      <article class="panel-section guide-article trust-page">
      <section class="guide-chapter"><h2>Your account information</h2>
      <p>Signing up with email requires your name, email and a password. Your phone and additional profile details are optional. The owner can view the private user directory; each member can view their own account details. Other members cannot see those contact details.</p>
      <p>If Google sign-in is enabled and you choose it, Google authenticates you and supplies a stable account identifier, your email and, when available, your name. 70Scholar uses and stores these to create or explicitly connect your account and sign you in. Google’s email claim is separate from verification by 70Scholar. Your Google password is not shared with 70Scholar; Google access and refresh tokens are not stored. Google processes your sign-in under its own policies.</p>
      <p>Hosting, storage and email providers process the information needed to provide their services. Contact the owner through the helpline about access or deletion; some records may need to be retained. Please do not post passwords, verification codes or personal contact details in project messages.</p></section>
      <section class="guide-chapter"><h2>Owner review before publication</h2>
      <p>Community opportunity submissions go to the owner for review before they are listed. New projects and later project changes also need owner approval before appearing in the marketplace.</p>
      <p>Drafts are private to their creator and the owner. Automated safety checks are not perfect; the owner reviews submissions and files, and members can contact the helpline about concerns.</p></section>
      <section class="guide-chapter"><h2>How project support works</h2>
      <p>When the owner has configured a payment link, supporters pay the owner first. The owner checks and confirms payment records and separately decides whether and how to support a project creator. A checkout visit alone is not confirmation, and the site does not automatically distribute funds.</p></section>
      <section class="guide-chapter"><h2>Questions or concerns?</h2>
      <p>Use the helpline in the footer to contact the owner about your account, a safety issue or a data concern. Do not send passwords or verification codes.</p></section>
      <section class="guide-chapter" id="student-stories"><h2>Student stories</h2>
      <p>Only stories that the owner has checked and has permission to share appear here. Personal contact details are not included.</p>'''
      + stories_html + '</section></article>')
