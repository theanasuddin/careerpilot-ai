"""What the documents people attach are called, and what they say, in English, Finnish, Swedish and
German.

Everything here is `fold`ed: small letters without dots and accents, because file names often come
that way.
"""

import re
from collections.abc import Mapping
from typing import Literal

from landswell.attachments.kinds import AttachmentKind
from landswell.cv.wording import PaperLanguage

# Not something to attach: a CV and a letter have their place elsewhere, and nobody has to show an
# employer their passport.
Misplaced = Literal["cv", "letter", "identity"]


def _any(*patterns: str) -> re.Pattern[str]:
    return re.compile(rf"\b(?:{'|'.join(patterns)})\b")


# What it's called: at the top of the page, and in the names of files.
NAMES: Mapping[AttachmentKind, re.Pattern[str]] = {
    "work_certificate": _any(
        r"certificates? of (?:employment|service|internship)",
        r"(?:work|employment|experience|service|internship|job) certificates?",
        r"(?:proof|confirmation|verification|statement) of employment",
        r"(?:employment|work) (?:verification|confirmation|reference)(?: letter)?",
        r"(?:employment|(?:work )?experience|relieving) letter",
        r"letter of (?:employment|experience)",
        r"\w*tyotodistus\w*", "palvelustodistus", "todistus tyosuhteesta", "harjoittelutodistus",
        "arbetsintyg", "arbetsbetyg", "tjanstgorings(?:intyg|betyg)", "tjanstebetyg",
        "anstallningsintyg", "arbetsgivarintyg", "praktikintyg",
        r"\w*arbeitszeugnis\w*", "zwischenzeugnis", r"praktik\w*zeugnis", "arbeitsbescheinigung",
        "tatigkeits(?:nachweis|zeugnis)", "dienstzeugnis", "beschaftigungsnachweis",
        "werkstudentenzeugnis", "ausbildungszeugnis",
    ),
    "diploma": _any(
        r"degree certificates?", r"certificate of (?:the )?(?:degree|graduation)",
        r"(?:provisional|graduation) certificate", r"diploma(?! supplement)",
        r"(?:higher |senior )?secondary (?:school |education )?certificate",
        r"matriculation (?:examination )?certificate", r"abitur\w*", "hsc", "ssc",
        r"\w*tutkintotodistus\w*", r"ylioppilastodistus",
        "examens(?:bevis|betyg)", r"studentexamen\w*", "gymnasieexamen",
        r"\w*urkunde", r"(?:abschluss|diplom|reife|bachelor|master|hochschul|prufungs)zeugnis",
        "zeugnis der (?:allgemeinen hochschulreife|fachhochschulreife)",
    ),
    "transcript": _any(
        r"transcripts?(?: of (?:academic )?(?:records?|grades|studies))?", "diploma supplement",
        r"grade (?:sheet|report|card)", r"marks? ?sheets?",
        r"statement of (?:marks|results|grades|study)",
        r"\w*suoritusote\w*", "opintorekister(?:iote|in ote)", "opintosuoritukset",
        "tutkintotodistuksen liite", "opintoote",
        r"\w*studieutdrag", "studieprestationsutdrag", "registerutdrag", "resultatintyg",
        "betygsutdrag", "studieintyg",
        "noten(?:spiegel|ubersicht|auszug|bescheinigung)",
        "leistungs(?:ubersicht|nachweis|spiegel)", "studienverlaufsbescheinigung",
    ),
    "certificate": _any(
        r"certificates? of (?:\w+ )?(?:completion|achievement|attendance|participation|"
        r"accomplishment|training|excellence)",
        r"(?:course|professional|verified|training|completion|specialization) certificates?",
        "statement of accomplishment", "nanodegree", r"certified(?: \w+)+", r"\w+ certified",
        "certifications?",
        "kurssitodistus", "osallistumistodistus", "koulutustodistus", "suoritusmerkinta",
        "kurs(?:intyg|bevis)", "deltagar(?:intyg|bevis)", "utbildnings(?:intyg|bevis)",
        r"teilnahme(?:bescheinigung|bestatigung|zertifikat)", r"\w*zertifikat",
    ),
    "language": _any(
        "ielts", "toefl", "toeic", "cambridge (?:assessment )?english",
        "certificate in advanced english", "first certificate in english", "linguaskill",
        "pte academic", "pearson test of english", "duolingo english test",
        r"yleinen kielitutkinto", r"yleis\w+ kielitutkin\w+", "yki", r"kielit\w*todistus",
        r"valtionhallinnon kielitutkin\w+", "national certificates? of language proficiency",
        "sprakintyg", r"(?:allman(?:na)? )?sprakexam\w+", "swedex", "tisus",
        r"goethe zertifikat", "telc", "testdaf", "dsh",
        "sprach(?:zertifikat|zeugnis|nachweis|diplom)", "osd zertifikat",
        "delf", "dalf", "dele", "hsk", "jlpt", "topik", r"norskprov\w+", "prove i dansk",
        r"(?:\w+ )?language (?:proficiency )?(?:certificate|test|exam\w*)",
        r"(?:english|finnish|swedish|german) (?:proficiency )?(?:certificate|test|exam\w*)",
        "test report form",
    ),
    "reference": _any(
        "letters? of (?:recommendation|reference)", "(?:reference|recommendation) letters?",
        "(?:reference|recommendation) for", "recommendation",
        r"suosit(?:us|telu)(?:kirje\w*)?",
        "rekommendation(?:sbrev)?", "referensbrev",
        "empfehlung(?:sschreiben)?", "referenzschreiben",
    ),
    "work_sample": _any(
        "portfolio", "case study", "work samples?", r"tyonay\w+", r"arbetsprov\w*",
        r"arbeitsproben?", "white ?paper", "(?:technical|project) report",
        r"(?:(?:master|bachelor|doctoral|phd) (?:s )?)?thesis", "dissertation",
        "diplomityo", "pro gradu(?: tutkielma)?", "opinnaytetyo",
        "(?:kandidaatin|maisterin)(?:tyo|tutkielma)", "vaitoskirja",
        "examensarbete", "kandidatuppsats", "avhandling",
        "(?:master|bachelor|diplom|abschluss)arbeit",
    ),
}  # fmt: skip

# Short names that people give their files. In the middle of a text these say nothing.
FILE_NAMES: Mapping[AttachmentKind, re.Pattern[str]] = {
    "work_certificate": _any("employment", "experience", "arbetsgivare"),
    "diploma": _any(
        "degree", "graduation", "tutkinto", "examen", "bachelor", "masters", "master s",
        "b ?sc", "m ?sc", "abschluss",
    ),
    "transcript": _any("grades?", "marks", r"opintosuor\w*", "opinnot", "noten"),
    "certificate": _any("cert", "course", "kurssi", "kurs", "training", "koulutus"),
    "reference": _any("references?", r"recommend\w*", "lor", "referens", "referenz"),
    "work_sample": _any("samples?", "projects?", "gradu", "dippa"),
}  # fmt: skip

# What stands in the text of each. One of these alone says little.
PHRASES: Mapping[AttachmentKind, re.Pattern[str]] = {
    "work_certificate": _any(
        r"(?:has been|was|is|were) (?:\w+ )?employed", r"employed (?:by|at|with|as|from|since)",
        r"(?:has |have )?worked (?:at|for|with|in|as)", r"(?:our|this) (?:company|employee)",
        r"(?:main |key )?(?:duties|responsibilities|tasks)", "employment (?:relationship|period)",
        r"(?:during|throughout) (?:his|her|their) (?:time|employment|tenure|internship)",
        r"served (?:this|our|the)", "reason for leaving", "position held",
        r"tyosuh\w+", r"tyotehtav\w+", r"tyoskennel\w+", r"tehtav(?:assa|issa|ina|animike)",
        r"palvelukses\w+", "tyotaito", "kaytos",
        r"anstall\w+", "arbetsuppgifter", "arbetat", "tjanstgjort", "vart foretag",
        r"beschaftig\w+", "tatig", "aufgaben", r"unsere\w* (?:unternehmen|hause?|firma)",
        "arbeitsverhaltnis", "zu unserer (?:vollen|vollsten) zufriedenheit",
    ),
    "diploma": _any(
        r"(?:the|a) degree of", "degree in",
        "(?:bachelor|master|doctor|licentiate) (?:s )?(?:of|in)",
        r"(?:hereby )?confer(?:s|red)?", "has been awarded", "all the rights", "cum laude",
        r"(?:\w+ )?(?:kandidaatin|maisterin|insinoorin|tohtorin|tradenomin|tutkinnon)",
        r"\w*(?:kandidat|master|magister|ingenjors|hogskole|doktors)examen", "avlagt",
        "akademischen grad", "verleiht", "hat die (?:bachelor|master)prufung", "rector", "rehtori",
        "rektor", "dekaani", "dean", "vice chancellor",
    ),
    "transcript": _any(
        "ects", "credits?", r"opintopiste\w*", "op", r"arvosan\w+", "c?gpa", "hogskolepoang",
        "hp", "grade points?", "course code", "semester", "leistungspunkte",
        "grading (?:scale|system)",
        "weighted average", r"painotettu keskiarvo",
    ),
    "certificate": _any(
        r"(?:has )?(?:successfully )?(?:completed|passed|finished|attended|participated in)",
        "for completing", "credential id", r"verify (?:at|this|the)", "learning hours", "coursera",
        "udemy", "edx", "udacity", "linkedin learning", "datacamp", "pluralsight", "freecodecamp",
        "codecademy", "hackerrank", "futurelearn", "microsoft learn", "aws training", "scrum org",
        "scrum alliance", "elements of ai", "mooc", "online course", "instructors?",
        "on suorittanut", r"(?:on )?osallistu(?:nut|i)", r"kurss?i\w*",
        r"har (?:genomgatt|deltagit|slutfort|genomfort)", "kursen",
        "teilgenommen", "erfolgreich (?:abgeschlossen|absolviert)", "schulung", "lehrgang",
    ),
    "language": _any(
        "listening", "speaking", "reading", "writing", "cefr", "band score", "test taker",
        "common european framework", r"puhu\w+", r"(?:kuullun|tekstin|luetun) ymmartami\w+",
        r"kirjoittami\w+", r"kielitai\w+", r"(?:hor|lese?|las)(?:verstehen|forstaelse)",
        "gemeinsamen europaischen referenzrahmen", r"sprakkunskap\w*", "candidate number",
    ),
    "reference": _any(
        r"(?:highly |warmly |strongly |gladly |wholeheartedly |happily |can )?"
        r"recommend (?!\w*ed\b)\w+",
        "pleasure to recommend", "without (?:any )?(?:hesitation|reservations?)",
        "(?:feel free|don t hesitate|do not hesitate) to contact me", r"suosittele\w+",
        r"rekommendera\w*", r"empfehlen?", "to whom it may concern", "i have known",
        "i (?:had|have had) the pleasure", "reported (?:directly )?to me",
        "i was (?:his|her|their)",
        "olen tuntenut", "oli esihenkilonsa", "jag har varit",
    ),
    "work_sample": _any(
        "abstract", "tiivistelma", "sammandrag", "zusammenfassung", "supervisors?", "examiners?",
        "table of contents", "sisallysluettelo", "innehallsforteckning", "inhaltsverzeichnis",
        "the problem", "my role", "what i learned", "outcome",
    ),
}  # fmt: skip

# On its own at the top of a page, each of these can be either of two.
EITHER: Mapping[str, Mapping[AttachmentKind, float]] = {
    "zeugnis": {"work_certificate": 3, "diploma": 2},
    "todistus": {"certificate": 2.5, "work_certificate": 2},
    "certificate": {"certificate": 3, "diploma": 1, "work_certificate": 1},
    "intyg": {"certificate": 2.5, "work_certificate": 2},
    "diplom": {"certificate": 2, "diploma": 2.5},
    "bescheinigung": {"certificate": 2.5, "work_certificate": 1.5},
    "to whom it may concern": {"reference": 2, "work_certificate": 2},
}

MISPLACED: Mapping[Misplaced, re.Pattern[str]] = {
    "cv": _any(
        "curriculum vitae", "cv", "resume", "ansioluettelo", "meritforteckning", "lebenslauf"
    ),
    "letter": _any(
        "cover letter", "application letter", "motivation letter", "letter of motivation",
        "tyohakemus", "hakemuskirje", "hakukirje", "personligt brev", "anschreiben",
        "bewerbungsschreiben", "motivationsschreiben",
    ),
    "identity": _any(
        "residence permit", r"oleskelulupa\w*", "uppehallstillstand", "aufenthaltstitel",
        "passport", "passi", "driv(?:ing|er s) licen[cs]e", "ajokortti", "korkort", "fuhrerschein",
        "(?:national )?(?:id|identity) card", "henkilokortti", "personalausweis", "kela kortti",
    ),
}  # fmt: skip
# Headings that only a CV has together.
CV_HEADINGS = _any(
    "work experience", "professional experience", "experience", "employment history", "education",
    "skills", "technical skills", "languages", "references", "projects", "tyokokemus", "koulutus",
    "kielitaito", "taidot", "osaaminen", "arbetslivserfarenhet", "utbildning", "kompetenser",
    "berufserfahrung", "ausbildung", "kenntnisse", "sprachkenntnisse", "sprachen",
)  # fmt: skip

# A document with one of these isn't in English. Many have its English name below.
WRITTEN_IN: Mapping[PaperLanguage, re.Pattern[str]] = {
    "fi": _any(
        r"\w*todistus", r"\w*suoritusote", r"\w*kielitutkinto", r"opintojakso\w*", r"tyosuh\w+",
        "suosituskirje", "opinnaytetyo", "diplomityo",
    ),
    "sv": _any(r"\w{3,}intyg", r"\w*betyg", r"\w*(?:kurs|examens|deltagar)bevis", r"\w*utdrag",
               "genomgatt", "rekommendation", "examensarbete"),
    "de": _any(r"\w*zeugnis", r"\w*urkunde", r"\w*zertifikat", r"\w*bescheinigung", "verleiht",
               "notenspiegel", "empfehlungsschreiben", r"(?:master|bachelor)arbeit"),
}  # fmt: skip

# Who gives out certificates, under the names that stand on them.
PROVIDERS: Mapping[str, str] = {
    "amazon web services": "Amazon Web Services", "aws training": "Amazon Web Services",
    "google cloud": "Google Cloud", "google career certificates": "Google",
    "microsoft certified": "Microsoft", "microsoft learn": "Microsoft",
    "deeplearning ai": "DeepLearning.AI", "databricks": "Databricks", "snowflake": "Snowflake",
    "linux foundation": "The Linux Foundation", "hashicorp": "HashiCorp", "red hat": "Red Hat",
    "scrum org": "Scrum.org", "scrum alliance": "Scrum Alliance", "istqb": "ISTQB",
    "project management institute": "Project Management Institute", "axelos": "AXELOS",
    "oracle university": "Oracle", "cisco networking academy": "Cisco Networking Academy",
    "cisco": "Cisco", "comptia": "CompTIA", "isc2": "ISC2", "isaca": "ISACA", "nvidia": "NVIDIA",
    "meta staff": "Meta", "ibm": "IBM", "hubspot academy": "HubSpot Academy",
    "stanford online": "Stanford Online", "mongodb university": "MongoDB",
    "freecodecamp": "freeCodeCamp", "elements of ai": "University of Helsinki",
    "kaggle": "Kaggle", "hugging face": "Hugging Face", "datacamp": "DataCamp",
    "udacity": "Udacity", "pluralsight": "Pluralsight", "codecademy": "Codecademy",
    "linkedin learning": "LinkedIn Learning", "udemy": "Udemy", "futurelearn": "FutureLearn",
    "edx": "edX", "coursera": "Coursera",
}  # fmt: skip
