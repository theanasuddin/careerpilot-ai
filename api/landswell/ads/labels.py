"""The words that sites put around an ad: labels before a fact, such as "Location: Tampere", and
what's on their buttons."""

import re

from landswell.sources.text import employment_type_from, fold, work_mode_from

_LABELS: dict[str, str] = {
    label: kind
    for kind, labels in {
        "title": "job title|title|position|position title|role|vacancy|tehtävänimike|tehtävä|"
        "nimike|"
        "työtehtävä|titel|befattning|yrkesroll|roll|stilling|stillingsbetegnelse|stelle|"
        "stellenbezeichnung",
        "company": "company|employer|organisation|organization|company name|hiring company|"
        "hiring organization|työnantaja|yritys|organisaatio|arbetsgivare|företag|arbejdsgiver|"
        "virksomhed|arbeidsgiver|bedrift|arbeitgeber|unternehmen|firma",
        "location": "location|locations|job location|work location|place of work|workplace|place|"
        "city|office|office location|based in|sijainti|sijainnit|työpaikan sijainti|paikkakunta|"
        "toimipaikka|"
        "työn sijainti|työskentelypaikka|kaupunki|työpaikka|kunta|ort|arbetsort|plats|stad|"
        "arbejdssted|sted|arbeidssted|standort|arbeitsort|einsatzort|dienstsitz",
        "closes_on": "deadline|application deadline|apply by|apply before|closing date|closes|"
        "closing|last day to apply|last application date|application period ends|"
        "application period|hakuajan deadline|"
        "applications close|hakuaika päättyy|haku päättyy|viimeinen hakupäivä|hae viimeistään|"
        "hakuaika|sista ansökningsdag|ansök senast|sista ansökningsdatum|ansøgningsfrist|"
        "søknadsfrist|bewerbungsfrist|frist",
        "salary": "salary|salary range|pay|pay range|compensation|wage|palkka|palkkaus|"
        "palkkahaarukka|kuukausipalkka|lön|lønn|løn|gehalt|vergütung",
        "employment_type": "employment type|type of employment|job type|contract type|contract|"
        "employment|työsuhde|työsuhteen tyyppi|työsuhteen kesto|työaika|työn luonne|"
        "anställningsform|anställningstyp|anställning|omfattning|ansættelsesform|"
        "ansettelsesform|anstellungsart|beschäftigungsart|vertragsart",
        "work_mode": "work mode|workplace type|work model|workplace model|way of working|"
        "remote work|working mode|working model|work arrangement|work setup|location type|remote|"
        "remote status|remote type|work type|etätyö|etätyömahdollisuus|työmuoto|"
        "työskentelytapa|distansarbete|arbetssätt|arbeitsmodell|homeoffice",
    }.items()
    for label in labels.split("|")
}

# Counters and dates count as well. None of it is anybody's title or name.
_BUTTON = re.compile(
    r"^(?:apply(?: now| here| for this job| on company.*)?|easy apply|save(?: job| this job)?|"
    r"saved|share(?: this job| job)?|follow|following|report(?: this)? job|show more.*|see more.*|"
    r"back(?: to.*)?|home|jobs?|careers?|open positions|all jobs|search|menu|log ?in|sign ?in|"
    r"sign ?up|register|print|copy link|new|promoted(?: by.*)?|verified|premium|job description|"
    r"about the job|description|overview|details|view (?:job|company|all).*|more options|"
    r"actively (?:hiring|recruiting|reviewing).*|be (?:an|among).*applicants?|"
    r"over \d+ .*|\d+ (?:applicants?|people|views|connections?).*|.*\bclicked apply\b.*|"
    r"(?:re)?posted.*|published.*|listed.*|\d+ (?:minute|hour|day|week|month)s? ago.*|"
    r"julkaistu.*|ilmoitettu.*|päivitetty.*|hae(?: nyt| työpaikkaa| paikkaa.*)?|tallenna|jaa|"
    r"kirjaudu.*|etusivu|avoimet työpaikat|työpaikat|takaisin.*|seuraa.*|näytä.*|"
    r"ansök(?: nu| här)?|spara|dela|publicerad.*|tillbaka.*|logga in|lediga jobb|"
    r"jetzt bewerben|speichern|teilen|zurück.*|veröffentlicht.*|skip to.*|.* logo|logo|"
    r"matches your.*|meet the hiring team|message|job poster.*|see how you compare.*)$",
    re.IGNORECASE,
)


# What the words are made of that say how someone works, and for how long
_TERMS = set(
    """
    hybrid hybridi hybridityo remote remotely etatyo onsite on site lahityo in office fully 100
    full time part permanent temporary fixed term contract contractor freelance internship
    trainee thesis summer regular kokoaikainen osa aikainen vakituinen maaraaikainen kesatyo
    harjoittelija diplomityo work working workplace job employment position role type or and tai ja
    """.split()  # noqa: SIM905
)


def label_kind(said: str) -> str | None:
    """Which fact comes after these words, or None when they aren't a label."""
    return _LABELS.get(said.strip().rstrip(":").strip().lower())


def is_a_term(said: str) -> bool:
    """ "Hybrid", "Full-time" or "Permanent position", and nothing else."""
    words = fold(said).split()
    known = work_mode_from(said) or employment_type_from(said)
    return known is not None and _TERMS.issuperset(words)


def is_button(line: str) -> bool:
    """Something to press or to count on a job site: "Apply now", "Posted 3 days ago"."""
    return _BUTTON.match(line.strip()) is not None
