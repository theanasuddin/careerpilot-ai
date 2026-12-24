"""The emails that Supabase sends for us. What we'd paste there has to be what's in the code."""

import re

import pytest

from careerpilot.emails.sign_in import TEMPLATES
from careerpilot.scripts.email_templates import FOLDER


@pytest.mark.parametrize(
    ("name", "kind"), [("invite.html", "invite"), ("magic-link.html", "email")]
)
def test_the_copies_to_paste_are_up_to_date(name: str, kind: str) -> None:
    html = (FOLDER / name).read_text(encoding="utf-8")
    assert html == TEMPLATES[name], "Run python -m careerpilot.scripts.email_templates"
    # Supabase knows these two, and anything else between braces would come out empty.
    assert set(re.findall(r"\{\{.*?\}\}", html)) == {"{{ .SiteURL }}", "{{ .TokenHash }}"}
    link = f"{{{{ .SiteURL }}}}/auth/confirm?token_hash={{{{ .TokenHash }}}}&amp;type={kind}"
    assert html.count(f'href="{link}"') == 1
