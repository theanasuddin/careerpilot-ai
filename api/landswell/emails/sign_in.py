"""The two emails that Supabase sends for us, in the look of our own. Supabase keeps them in its
settings and fills in what stands between the double braces. After a change here, write them out
again (scripts/email_templates.py) and paste them there."""

from landswell.emails.page import Buttons, Item, Link, Listing, Page, as_html

_SITE = "{{ .SiteURL }}"
_ENTER = f"{_SITE}/auth/confirm?token_hash={{{{ .TokenHash }}}}&type="
_PRIVACY = Link("What Landswell keeps about you", f"{_SITE}/privacy")

INVITE = Page(
    subject="You're invited to Landswell",
    preview="It finds jobs that fit your CV and helps you apply.",
    heading="You're invited to Landswell",
    date="",
    summary=(
        "Anas Uddin would like you to try it. It looks for software, data and AI jobs in Finland "
        "and the rest of Europe, and helps you apply for the ones worth your time."
    ),
    blocks=(
        Buttons(
            (
                Link("Accept the invite", f"{_ENTER}invite"),
                Link("Look around first", f"{_SITE}/demo"),
            )
        ),
        Listing(
            "What it does for you",
            (
                Item(
                    "Reads employers' job boards every four hours",
                    "Each opening gets a score against your CV, and every morning you get the "
                    "best ones.",
                ),
                Item(
                    "Says why a job fits",
                    "You see what the ad asks for, what you have for it and what you'd lack.",
                ),
                Item(
                    "Helps you write the application",
                    "A letter, answers and a CV for the job, held to what's true about you. You "
                    "send them yourself.",
                ),
            ),
        ),
    ),
    small_print=(
        "The button works once, within an hour. After that, type this email address on the sign-in "
        "page and you get a new link."
    ),
    small_links=(Link("Sign-in page", f"{_SITE}/sign-in"), _PRIVACY),
)

SIGN_IN = Page(
    subject="Your Landswell sign-in link",
    preview="It works once, within an hour.",
    heading="Sign in to Landswell",
    date="",
    summary="Press the button and you're in, on this device or any other.",
    blocks=(Buttons((Link("Sign in", f"{_ENTER}email"),)),),
    small_print=(
        "The button works once, within an hour. If you didn't ask for this email, just ignore it."
    ),
    small_links=(_PRIVACY,),
)

TEMPLATES = {"invite.html": as_html(INVITE), "magic-link.html": as_html(SIGN_IN)}
