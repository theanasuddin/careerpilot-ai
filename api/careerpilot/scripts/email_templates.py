"""Write the emails that Supabase sends for us to docs/email-templates, ready to be pasted there.

uv run python -m careerpilot.scripts.email_templates
"""

from pathlib import Path

from careerpilot.emails.sign_in import TEMPLATES

FOLDER = Path(__file__).parents[3] / "docs" / "email-templates"


def main() -> None:
    for name, html in TEMPLATES.items():
        (FOLDER / name).write_text(html, encoding="utf-8")
        print(f"Wrote {FOLDER / name}")


if __name__ == "__main__":
    main()
