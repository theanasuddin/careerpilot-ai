"""The two emails that Supabase sends for us, in the look of our own. Supabase keeps them in its
settings and fills in what stands between the double braces. After a change here, write them out
again (scripts/email_templates.py) and paste them there."""

from careerpilot.emails.page import Link, Page, as_html

_SITE = "{{ .SiteURL }}"
_ENTER = f"{_SITE}/auth/confirm?token_hash={{{{ .TokenHash }}}}&type="
_PRIVACY = Link("What CareerPilot keeps about you", f"{_SITE}/privacy")

INVITE = Page(
    subject="You're invited to CareerPilot",
    preview="It finds jobs that fit your CV and helps you apply.",
    heading="You're invited to CareerPilot",
    date="",
    summary=(
        "Anas Uddin would like you to try it. CareerPilot looks for software, data and AI jobs in "
        "Finland and the rest of Europe, tells you which ones fit your CV and why, and helps you "
        "write the application."
    ),
    button=Link("Accept the invite", f"{_ENTER}invite"),
    small_print=(
        "The button works once, within an hour. After that, type this email address on the sign-in "
        "page and you get a new link."
    ),
    small_links=(Link("Sign-in page", f"{_SITE}/sign-in"), _PRIVACY),
)

SIGN_IN = Page(
    subject="Your CareerPilot sign-in link",
    preview="It works once, within an hour.",
    heading="Sign in to CareerPilot",
    date="",
    summary="Press the button and you're in, on this device or any other.",
    button=Link("Sign in", f"{_ENTER}email"),
    small_print=(
        "The button works once, within an hour. If you didn't ask for this email, just ignore it."
    ),
    small_links=(_PRIVACY,),
)

TEMPLATES = {"invite.html": as_html(INVITE), "magic-link.html": as_html(SIGN_IN)}
