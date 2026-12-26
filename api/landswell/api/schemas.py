"""Request and response shapes. The web app's TypeScript types are generated from these."""

import re
import uuid
from datetime import date, datetime, time
from typing import Annotated, Any, Literal, Self
from zoneinfo import available_timezones

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    PlainSerializer,
    StringConstraints,
    computed_field,
    field_validator,
    model_validator,
)

from landswell.agent.steps import StepStatus
from landswell.applications.board import Outcome, Stage
from landswell.applications.nudges import Kind as NudgeKind
from landswell.attachments.asked import Wanted
from landswell.attachments.facts import FactKind
from landswell.attachments.kinds import AttachmentKind
from landswell.attachments.words import Misplaced
from landswell.core.steps import StepKind
from landswell.cv.changes import ChangeKind, ChangeState, PartKind, TextKind, key_of, key_of_own
from landswell.cv.wording import Headed, PaperLanguage
from landswell.db.usage import Share
from landswell.documents.draft import Draft
from landswell.documents.extract import FileKind
from landswell.documents.identity import PrivateKind
from landswell.documents.naming import FileNames
from landswell.interviews.planned import Kind as InterviewKind
from landswell.interviews.practice import Kind as RemarkKind
from landswell.interviews.topics import Focus as InterviewFocus
from landswell.interviews.topics import Topic as QuestionTopic
from landswell.jobs.finding import WhyNoAd
from landswell.jobs.listing import JobSort, Places, Search
from landswell.jobs.search import EmploymentType, Verdict, WorkMode
from landswell.letters.store import Decision, Problem
from landswell.letters.text import LineKind
from landswell.llm.catalog import Kind as ModelWork
from landswell.llm.trouble import Trouble
from landswell.matching.evidence import Met
from landswell.matching.measure import Rating
from landswell.matching.rating import WayName
from landswell.matching.score import LimitName, Part
from landswell.matching.words import Strength
from landswell.profile.shapes import (
    MAX_ITEMS,
    MAX_LANGUAGES,
    MAX_LINKS,
    MAX_SKILLS,
    MAX_STORIES,
    ItemKind,
    JobAddress,
    LanguageLevel,
    OwnSection,
    OwnSections,
    ProfileItemIn,
    ShortText,
    SkillName,
    SpokenLanguage,
    Story,
    StoryTopic,
    WebAddress,
)
from landswell.reading.language_names import LanguageCode
from landswell.reading.people import MOST_CONTACTS
from landswell.typeset.advice import Advice
from landswell.typeset.design import (
    Choices,
    ColourName,
    Design,
    StyleName,
    TypefaceName,
)
from landswell.typeset.design import Part as CvPart
from landswell.typeset.ink import Ink
from landswell.typeset.reading import Found
from landswell.voice.measure import Contracts, Length
from landswell.voice.spelling import Spelling
from landswell.voice.tones import Opening, ToneName
from landswell.voice.voice import VoiceName
from landswell.voice.writing import ToneChoice, WritingChoices

Seniority = Literal["junior", "mid", "senior", "lead"]


def _blank_to_none(value: str | None) -> str | None:
    if value is None:
        return None
    value = value.strip()
    return value or None


def _as_a_phone(value: str | None) -> str | None:
    if value and not re.fullmatch(r"[+(\d][\d\s()./-]{5,}", value):
        raise ValueError("Write it with digits, such as +358 40 123 4567")
    return value


def _as_an_email(value: str | None) -> str | None:
    if value and not re.fullmatch(r"[^\s@<>\",;]+@[^\s@<>\",;.]+(?:\.[^\s@<>\",;.]+)+", value):
        raise ValueError("Write it like name@example.com")
    return value


Phone = Annotated[
    str | None, Field(max_length=40), AfterValidator(_blank_to_none), AfterValidator(_as_a_phone)
]
Email = Annotated[
    str | None, Field(max_length=200), AfterValidator(_blank_to_none), AfterValidator(_as_an_email)
]
Text80 = Annotated[str | None, Field(max_length=80), AfterValidator(_blank_to_none)]
Text120 = Annotated[str | None, Field(max_length=120), AfterValidator(_blank_to_none)]
Text160 = Annotated[str | None, Field(max_length=160), AfterValidator(_blank_to_none)]
Text2000 = Annotated[str | None, Field(max_length=2000), AfterValidator(_blank_to_none)]


ShortItem = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]


def _unique(items: list[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for item in items:
        key = item.casefold()
        if key not in seen:
            seen.add(key)
            result.append(item)
    return result


class ProfileIn(BaseModel):
    full_name: Text120 = None
    headline: Text160 = None
    city: Text80 = None
    country: Text80 = None
    # Left out, the one that's there stays. No model ever sees it.
    phone: Phone = None
    summary: Text2000 = None
    links: Annotated[list[WebAddress], Field(max_length=MAX_LINKS)] = []

    @field_validator("links")
    @classmethod
    def _tidy_links(cls, items: list[str | None]) -> list[str | None]:
        return list(dict.fromkeys(item for item in items if item))

    def values(self) -> dict[str, Any]:
        """What to store."""
        return self.model_dump(exclude=set() if "phone" in self.model_fields_set else {"phone"})


class ProfileOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    email: str | None
    full_name: str | None
    headline: str | None
    city: str | None
    country: str | None
    phone: str | None
    summary: str | None
    links: list[str]
    updated_at: datetime


class PreferencesIn(BaseModel):
    job_titles: Annotated[list[ShortItem], Field(max_length=20)] = []
    locations: Annotated[list[ShortItem], Field(max_length=20)] = []
    work_modes: list[WorkMode] = []
    employment_types: list[EmploymentType] = []
    seniority: Seniority | None = None
    excluded_companies: Annotated[list[ShortItem], Field(max_length=50)] = []

    @field_validator("job_titles", "locations", "excluded_companies")
    @classmethod
    def _dedupe(cls, items: list[str]) -> list[str]:
        return _unique(items)

    @field_validator("work_modes", "employment_types")
    @classmethod
    def _dedupe_choices(cls, items: list[str]) -> list[str]:
        return list(dict.fromkeys(items))


Weight = Annotated[int, Field(ge=0, le=100)]


class Weights(BaseModel):
    """How much each part of the score counts, next to the others."""

    skills: Weight
    experience: Weight
    role: Weight
    languages: Weight
    place: Weight
    education: Weight


class ScoringIn(BaseModel):
    weights: Weights
    # What keeps a score low whatever else fits.
    limit_language: bool
    limit_level: bool
    limit_role: bool
    limit_skills: bool
    only_my_places: bool

    @field_validator("weights")
    @classmethod
    def _something_counts(cls, value: Weights) -> Weights:
        if not any(value.model_dump().values()):
            raise ValueError("At least one part has to count")
        return value


class ScoringOut(ScoringIn):
    usual_weights: Weights


class PreferencesOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    job_titles: list[str]
    locations: list[str]
    work_modes: list[WorkMode]
    employment_types: list[EmploymentType]
    seniority: Seniority | None
    excluded_companies: list[str]
    updated_at: datetime


class NumbersOut(BaseModel):
    open_jobs: int
    employers: int


class ShareOut(BaseModel):
    """Something everyone gets so much of per day."""

    what: Share
    left: int
    a_day: int


class SharesOut(BaseModel):
    shares: list[ShareOut]
    # When all of them start again.
    renews_at: datetime


class ModelUseOut(BaseModel):
    """What one language model did in the last 24 hours, for everyone together."""

    name: str
    provider: str
    questions: int
    tokens: int
    # What its free plan allows in that time. Cloudflare counts something else, for all its models
    # together, so there it's nothing.
    questions_a_day: int | None
    tokens_a_day: int | None
    # How long an answer usually takes.
    seconds: float | None
    # When it takes questions again, if it's resting.
    back_at: datetime | None


class ModelsOut(BaseModel):
    models: list[ModelUseOut]


class SharedModelOut(BaseModel):
    """One of the free models that everyone here shares."""

    name: str
    title: str


class PickedModelOut(SharedModelOut):
    # Whether it goes through their own account.
    own: bool


class WorkOut(BaseModel):
    """A kind of work that a model does for someone, and which one."""

    kind: ModelWork
    # None when they leave it to us.
    picked: PickedModelOut | None
    # Who does it then, or when theirs has no answer. The first one is asked first.
    usual: list[SharedModelOut]


class ModelAccountOut(BaseModel):
    """Their account at OpenRouter."""

    connected_at: datetime
    # The page of our key there, where they can give it a limit or delete it.
    page: str
    # Why the last question within a day had no answer, if it had none, and that in words.
    trouble: Trouble | None
    said: str | None


class ModelChoicesOut(BaseModel):
    work: list[WorkOut]
    account: ModelAccountOut | None
    # OpenRouter's page where they say yes. None when this server has nothing to lock a key with.
    connect_at: str | None


class ModelPickIn(BaseModel):
    # None leaves it to us.
    name: str | None = Field(max_length=200)
    own: bool = False


class ConnectIn(BaseModel):
    """What OpenRouter sent back with them, and what their page kept to itself."""

    code: str = Field(min_length=1, max_length=500)
    verifier: str = Field(min_length=43, max_length=128)


class CreditOut(BaseModel):
    """What OpenRouter says about our key, in dollars and questions."""

    model_config = ConfigDict(from_attributes=True)

    used_this_month: float
    # What's left of the limit they've given it. None without one.
    left: float | None
    free_left: int | None
    free_a_day: int | None


class OfferedModelOut(BaseModel):
    """A model that someone can use with an account of their own."""

    name: str
    title: str
    maker: str
    # From 0 to 100, in tests of knowledge, science and code. None when nobody has tested it.
    strength: int | None
    free: bool
    # Dollars for a million tokens.
    to_read: float
    to_write: float
    # About how many dollars it takes for one of each kind of work.
    costs: dict[ModelWork, float]


class OfferOut(BaseModel):
    # The strongest first.
    models: list[OfferedModelOut]
    strongest: str | None
    best_for_its_price: str | None
    best_free: str | None
    # Whether we know who holds on to questions to look for misuse, and leave those out.
    strict: bool


class DemoOut(BaseModel):
    """What it takes to look around in the demo."""

    model_config = ConfigDict(from_attributes=True)

    token: str
    until: datetime


class MeOut(BaseModel):
    user_id: uuid.UUID
    email: str | None
    profile: ProfileOut
    preferences: PreferencesOut
    scoring: ScoringOut


class EmailSettingsIn(BaseModel):
    """What someone wants to hear from us, and when."""

    daily: bool
    hour: Annotated[int, Field(ge=0, le=23)]
    timezone: str
    # An email during the day about a new job with this score or a better one.
    alerts: bool
    alerts_from: Annotated[int, Field(ge=60, le=100)]
    # One the evening before a saved job closes, one the evening before an interview, and one on
    # Fridays about the week.
    closing: bool
    interviews: bool
    weekly: bool

    @field_validator("timezone")
    @classmethod
    def _known_timezone(cls, value: str) -> str:
        if value not in available_timezones():
            raise ValueError("We don't know that time zone.")
        return value


class LastEmailOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    subject: str
    created_at: datetime
    # Null when it didn't go out, or not yet.
    sent_at: datetime | None
    error: str | None


class EmailSettingsOut(EmailSettingsIn):
    # Whether there's a mail account to send them with.
    available: bool
    address: str | None
    last: LastEmailOut | None
    # How often they can still ask for one today.
    tries_left: int


class EmailSwitches(BaseModel):
    """All that the link in an email can see and change."""

    daily: bool
    alerts: bool
    closing: bool
    interviews: bool
    weekly: bool


Pixels = Annotated[int, Field(ge=1, le=20_000)]


class MessageIn(BaseModel):
    """What's wrong or missing, and where they were when they noticed."""

    message: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=3000)]
    # The page of the web app: "/jobs/1416".
    page: Annotated[str, StringConstraints(pattern=r"^/\S*$", max_length=500)]
    # How wide and how high their window is.
    window: tuple[Pixels, Pixels] | None = None


class InvitedIn(BaseModel):
    """The address an invitation went to."""

    email: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=320)]


class ProfileItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    kind: ItemKind
    title: str
    organization: str | None
    location: str | None
    start_date: str | None
    end_date: str | None
    is_current: bool
    url: str | None
    highlights: list[str]
    # Whether it's on their CV. What isn't still counts for matches and letters.
    on_cv: bool

    @computed_field
    @property
    def key(self) -> str:
        """What the addresses for CVs call it. The ID changes whenever the list gets saved."""
        return key_of(self)


class OwnSectionOut(OwnSection):
    @computed_field
    @property
    def key(self) -> str:
        return key_of_own(self.heading)


class SkillOut(BaseModel):
    slug: str
    name: str
    # "Databases", "Cloud and DevOps". Null for a skill our catalog doesn't have.
    group: str | None


class LanguageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    code: LanguageCode
    level: LanguageLevel


class FullProfileOut(ProfileOut):
    items: list[ProfileItemOut]
    skills: list[SkillOut]
    languages: list[LanguageOut]
    own_sections: list[OwnSectionOut]
    stories: list[Story]


class ItemsIn(BaseModel):
    items: Annotated[list[ProfileItemIn], Field(max_length=MAX_ITEMS)]


class SkillsIn(BaseModel):
    skills: Annotated[list[SkillName], Field(max_length=MAX_SKILLS)]


class LanguagesIn(BaseModel):
    languages: Annotated[list[SpokenLanguage], Field(max_length=MAX_LANGUAGES)]


class OwnSectionsIn(BaseModel):
    sections: OwnSections


class StoriesIn(BaseModel):
    stories: Annotated[list[Story], Field(max_length=MAX_STORIES)]


class KindedItemIn(ProfileItemIn):
    kind: ItemKind


class ReviewedCvIn(BaseModel):
    """What the person kept and corrected on the review page. Replaces the whole profile."""

    profile: ProfileIn
    items: Annotated[list[KindedItemIn], Field(max_length=MAX_ITEMS * 3)]
    skills: Annotated[list[SkillName], Field(max_length=MAX_SKILLS)]
    languages: Annotated[list[SpokenLanguage], Field(max_length=MAX_LANGUAGES)]
    # Left out, those on the profile stay.
    own_sections: OwnSections | None = None


DocumentStatus = Literal["uploaded", "reading", "waiting", "ready", "failed"]


class DocumentOut(BaseModel):
    id: uuid.UUID
    file_name: str
    kind: FileKind
    size_bytes: int
    pages: int | None
    status: DocumentStatus
    # "gpt-oss-120b on Groq", or "rules" when no model was available.
    read_by: str | None
    read_at: datetime | None
    # While waiting for a free model: when it's tried again.
    next_try_at: datetime | None
    # When its draft became the profile.
    applied_at: datetime | None
    created_at: datetime


class DocumentDetailOut(DocumentOut):
    # The CV's text, line by line. The draft's items point at these lines.
    lines: list[str]
    draft: Draft | None


class DocumentListOut(BaseModel):
    items: list[DocumentOut]
    reads_left_today: int


class ReadIn(BaseModel):
    # "rules" skips the models and reads only what our own rules can.
    method: Literal["model", "rules"] = "model"


class DownloadOut(BaseModel):
    url: str


# Certificates, diplomas, references and work samples


def _day_or_less(value: str | None) -> str | None:
    value = (value or "").strip() or None
    if value is not None:
        if not re.fullmatch(r"(?:19|20)\d\d(?:-\d\d(?:-\d\d)?)?", value):
            raise ValueError("Use a year, a month or a day, such as 2024, 2024-06 or 2024-06-14")
        date.fromisoformat(f"{value}-01-01"[:10])
    return value


class AttachmentIn(BaseModel):
    """What it is, in the words of whose it is."""

    kind: AttachmentKind
    title: ShortText = None
    issuer: ShortText = None
    issued_on: Annotated[str | None, Field(max_length=10), AfterValidator(_day_or_less)] = None


class ArrivedIn(BaseModel):
    """A large file that the browser has put into the person's own folder."""

    name: Annotated[str, Field(pattern=r"^in-[0-9a-f-]{36}\.pdf$")]
    file_name: Annotated[str, Field(max_length=300)] = ""


OfThePage = Annotated[float, Field(ge=0, le=1)]


class SpotIn(BaseModel):
    """A place on a page, in parts of its width and height, from its top left corner."""

    page: Annotated[int, Field(ge=0, le=100)]
    left: OfThePage
    top: OfThePage
    right: OfThePage
    bottom: OfThePage

    @model_validator(mode="after")
    def _has_a_size(self) -> Self:
        if self.right <= self.left or self.bottom <= self.top:
            raise ValueError("The corners are the wrong way round")
        return self


class SpotOut(BaseModel):
    page: int
    left: float
    top: float
    right: float
    bottom: float
    # What we found there. None when someone drew it.
    kind: PrivateKind | None


class CoverIn(BaseModel):
    # Without any, the file goes out as it came.
    bars: Annotated[list[SpotIn], Field(max_length=60)]


class PaperFactOut(BaseModel):
    """Something in a document that isn't on the profile, or is there in another way."""

    key: str
    kind: FactKind
    # "It says August 2024 to May 2026."
    says: str
    # "Your profile says since August 2024."
    now: str | None
    # The words for a yes
    yes: str
    # Where it stands in the document
    line: str | None


class FactsIn(BaseModel):
    take: Annotated[list[str], Field(max_length=40)] = []
    # Not for their profile, and the way back from that
    drop: Annotated[list[str], Field(max_length=40)] = []
    bring_back: Annotated[list[str], Field(max_length=40)] = []


class AttachmentOut(BaseModel):
    id: uuid.UUID
    kind: AttachmentKind
    title: str | None
    issuer: str | None
    # "2024", "2024-06" or "2024-06-14"
    issued_on: str | None
    language: PaperLanguage | None
    # "Work certificate, Saunavuoro"
    label: str
    # What it's called when it goes out: "Mira-Lind-Work-Certificate-Saunavuoro.pdf"
    name: str
    # What it was called when it came.
    file_name: str
    # Of what goes out
    size_bytes: int
    pages: int
    # Whether its words come from a picture, and may have been misread
    is_scan: bool
    # With a digital signature
    signed: bool
    # What anyone can see who gets it: an identity code, a birth date
    shows: list[PrivateKind]
    # Whether something is under a black bar
    covered: bool
    # Whether they've said that we got it right.
    checked: bool
    # How many things it could add to their profile
    offers: int
    created_at: datetime


class AttachmentDetailOut(AttachmentOut):
    # Where anyone can look up whether it's real
    link: str | None
    # A CV, a letter or a passport, which belongs somewhere else.
    looks_like: Misplaced | None
    # Whether we could make out any words
    is_read: bool
    # The model that sorted it, when our rules couldn't
    read_by: str | None
    found: list[SpotOut]
    bars: list[SpotOut]
    facts: list[PaperFactOut]


class AttachmentAddedOut(AttachmentDetailOut):
    # The same file was there already.
    was_there: bool


class AttachmentListOut(BaseModel):
    items: list[AttachmentOut]
    bytes_used: int
    bytes_at_most: int
    items_at_most: int


# What to send for one job


class AskOut(BaseModel):
    """A document that an ad asks for, and the sentence that does."""

    what: Wanted
    line: str
    optional: bool
    is_there: bool


class MissingOut(BaseModel):
    what: Wanted
    line: str
    optional: bool
    # Where to get one
    how: str


class PackPartOut(BaseModel):
    # "letter", "cv" or the ID of a document
    key: str
    label: str
    # The name of the file, with its ending. Empty when there's no file yet.
    name: str
    chosen: bool
    suggested: bool
    # Why we'd send it, or leave it out
    why: str
    ready: bool
    # Of a document. A letter and a CV are only counted once they're set in type.
    pages: int | None
    size_bytes: int | None
    shows: list[PrivateKind]


class PackOut(BaseModel):
    asked: list[AskOut]
    # The sentences that say a letter isn't needed, that everything goes in one file, and which
    # language it has to be in
    no_letter: str | None
    one_file: str | None
    written: PaperLanguage | None
    written_line: str | None
    # In the order they go out
    parts: list[PackPartOut]
    missing: list[MissingOut]
    # What to look at before it goes out
    notes: list[str]
    # Whether they picked the parts themselves
    is_theirs: bool
    # What all of it together is called, without an ending
    name: str


class PackIn(BaseModel):
    letter: bool
    cv: bool
    attachments: Annotated[list[uuid.UUID], Field(max_length=60)]


class FieldErrorOut(BaseModel):
    path: str
    message: str


class ErrorBody(BaseModel):
    code: str
    message: str
    fields: list[FieldErrorOut] | None = None


class ErrorOut(BaseModel):
    """Every error the API returns has this shape."""

    error: ErrorBody


ERROR_RESPONSES: dict[int | str, dict[str, object]] = {
    401: {"model": ErrorOut, "description": "Not signed in, or the session has ended"},
    403: {"model": ErrorOut, "description": "The demo doesn't do this"},
    422: {"model": ErrorOut, "description": "Some fields need fixing"},
}

LocationScope = Literal["europe", "global", "outside", "unknown"]


FinnishNeed = Literal["required", "likely", "plus", "not_required", "not_mentioned"]


class CompanyRef(BaseModel):
    # Null for a job that someone added: it comes from no board we follow.
    id: int | None
    slug: str | None
    name: str
    website: str | None


class JobSkillOut(BaseModel):
    slug: str
    name: str
    # Whether it's on the person's profile, directly or through another skill: someone who
    # knows Next.js knows React.
    have: bool
    # The skill that brings it along when their profile doesn't name it: Linux, for Ubuntu.
    through: str | None


class MatchOut(BaseModel):
    """How well a job fits the person."""

    score: int
    strength: Strength
    # What holds the score down the most, and a few words about it: "Far above your level".
    limited_by: LimitName | None
    note: str | None
    in_my_places: bool


FeedbackReason = Literal["work", "level", "skills", "language", "place", "employer"]


class FeedbackIn(BaseModel):
    verdict: Verdict
    # Why it isn't a match, when someone wants to say.
    reasons: Annotated[list[FeedbackReason], Field(max_length=6)] = []


class FeedbackOut(FeedbackIn):
    model_config = ConfigDict(from_attributes=True)


class ApplicationRefOut(BaseModel):
    """Where someone is with a job, for wherever the job is shown."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    stage: Stage
    outcome: Outcome | None
    # Why the agent picked it, in its own words. Null when they saved it themselves.
    reason: str | None
    # Whether there's something in it, such as a date or a note, that would be lost with it.
    started: bool
    created_at: datetime


class ContactOut(BaseModel):
    """Someone an ad names for questions."""

    model_config = ConfigDict(from_attributes=True)

    name: str | None
    role: str | None
    email: str | None
    phone: str | None


class JobSummaryOut(BaseModel):
    id: int
    title: str
    company: CompanyRef
    location_text: str | None
    countries: list[str]
    cities: list[str]
    location_scope: LocationScope
    work_mode: WorkMode | None
    employment_type: EmploymentType | None
    language: str | None
    listed_at: datetime
    closed_at: datetime | None
    # The last day to apply, when the ad names one. It can be over while the ad is still up.
    closes_on: date | None
    # What the job pays, when the ad says so: "€4,500 to €5,800 a month".
    salary: str | None
    # This person added it. Only they see it.
    mine: bool
    # Written for the demo. The employer doesn't exist.
    made_up: bool
    # Null until the ad has been read, about a minute after it's found.
    finnish: FinnishNeed | None
    seniority: Literal["intern", "junior", "mid", "senior", "lead"] | None
    years: int | None
    # The first few skills the ad asks for.
    skills: list[JobSkillOut]
    # Null until the ad has been read and the profile has something to compare.
    match: MatchOut | None
    feedback: Verdict | None
    application: ApplicationRefOut | None


class FactOut(BaseModel):
    """One thing a line of an ad asks for, and what the profile says about it."""

    model_config = ConfigDict(from_attributes=True)

    label: str
    met: Met
    # The person's own words when `quoted`, and then `where` is the job or project they're from.
    text: str
    where: str | None
    quoted: bool


class RequirementLineOut(BaseModel):
    text: str
    # A model's translation, for ads in other languages. Null when there is none.
    english: str | None
    skills: list[JobSkillOut]
    # "Python, Go or similar": one of the skills is enough.
    any_of: bool
    # Whether the profile has it. Null when the line asks for nothing we can compare.
    met: Met | None
    facts: list[FactOut]


class LanguageNeedOut(BaseModel):
    # More than one means any of them will do.
    names: list[str]
    need: Literal["required", "plus", "not_required", "implied"]
    evidence: str
    your_level: LanguageLevel | None


class ConditionOut(BaseModel):
    kind: Literal["clearance", "citizenship", "right_to_work", "no_support", "support"]
    text: str


class RequirementsOut(BaseModel):
    must: list[RequirementLineOut]
    nice: list[RequirementLineOut]
    must_skills: list[JobSkillOut]
    nice_skills: list[JobSkillOut]
    mentioned_skills: list[JobSkillOut]
    languages: list[LanguageNeedOut]
    conditions: list[ConditionOut]


class EnglishVersionOut(BaseModel):
    """Written by a model, for ads in other languages."""

    title: str
    summary: str
    made_by: str


class ScorePartOut(BaseModel):
    part: Part
    # How well it fits, from 0 to 1.
    value: float
    # What that brings to the score, out of the most this part can bring.
    points: int
    weight: int
    text: str


class LimitOut(BaseModel):
    name: LimitName
    cap: int
    certain: bool
    text: str


class BreakdownOut(BaseModel):
    """What a score is made of."""

    # What the points of the parts add up to, before the limits.
    points: int
    parts: list[ScorePartOut]
    # The strictest first.
    limits: list[LimitOut]


class SourceLineOut(BaseModel):
    text: str
    where: str | None


class PointOut(BaseModel):
    kind: Literal["fit", "gap", "lead"]
    # What the employer wants, and what the person has for it. Empty in a gap when the profile
    # has nothing close.
    they: str
    you: str
    # The lines each half rests on, copied from the ad and the profile.
    ad: list[SourceLineOut]
    profile: list[SourceLineOut]


class ExplanationOut(BaseModel):
    """Written by a model, and checked against the lines it names."""

    model_config = ConfigDict(from_attributes=True)

    points: list[PointOut]
    made_by: str
    made_at: datetime


class JobOut(JobSummaryOut):
    department: str | None
    description_html: str
    url: str | None
    apply_url: str | None
    published_at: datetime | None
    first_seen_at: datetime
    last_seen_at: datetime
    # The ad's own words about the last day to apply and the pay.
    closing_text: str | None
    salary_text: str | None
    contacts: list[ContactOut]
    requirements: RequirementsOut | None
    english: EnglishVersionOut | None
    # False while the profile has no skills, so "have" says nothing yet.
    compared: bool
    breakdown: BreakdownOut | None
    explanation: ExplanationOut | None
    feedback_reasons: list[FeedbackReason]


class JobListQuery(Search):
    # Only what the job boards brought since then.
    new_since: datetime | None = None
    limit: Annotated[int, Field(ge=1, le=50)] = 20
    offset: Annotated[int, Field(ge=0, le=5000)] = 0


class JobListOut(BaseModel):
    items: list[JobSummaryOut]
    total: int
    limit: int
    offset: int
    # The order and the places used, which may be the usual ones.
    sort: JobSort
    places: Places
    # How many more there are outside the person's places.
    elsewhere: int
    # Whether there are scores at all.
    scored: bool


class BestMatchesOut(BaseModel):
    scored: bool
    items: list[JobSummaryOut]
    # Open jobs in the person's places that they haven't turned down.
    strong: int
    possible: int
    # Strong ones that they haven't rated or put on their board yet.
    strong_left: int
    # Strong ones found in the last few days.
    new_strong: int
    new_days: int
    # Strong ones open for over a year. They come after the other strong ones.
    long_open: int


class SampledJobOut(BaseModel):
    job_id: int
    rating: Rating | None


class RatingsOut(BaseModel):
    jobs: list[SampledJobOut]
    # How many ratings it takes before the numbers mean something.
    enough: int


class RatingIn(BaseModel):
    # Null takes a rating back.
    rating: Rating | None


class QualityOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    # Of its ten best, how many they'd apply to, and how many they'd at least consider.
    top_strong: int
    top_possible: int
    ndcg: float
    # Of all pairs they rated differently, the share where the better one is higher up.
    right_order: float


class WayOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    name: WayName
    quality: QualityOut


class FarOffOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    job_id: int
    title: str
    company: str
    score: int
    rating: Rating


class RatingReportOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    rated: int
    # Jobs where the score and the person used the same word.
    agree: int
    far_off: list[FarOffOut]
    # The scores first, then other ways of ranking the same jobs.
    ways: list[WayOut]


class FacetOut(BaseModel):
    value: str
    label: str
    count: int


class JobFiltersOut(BaseModel):
    countries: list[FacetOut]
    companies: list[FacetOut]
    work_modes: list[FacetOut]
    employment_types: list[FacetOut]
    languages: list[FacetOut]
    finnish: list[FacetOut]
    kinds: list[FacetOut]
    fits: list[FacetOut]
    feedback: list[FacetOut]
    # Whether the counts are for the person's places only. Countries always have them all.
    places: Places
    open_jobs: int
    company_count: int
    last_refreshed_at: datetime | None


def _single_line(value: str) -> str:
    return " ".join(value.split())


class SavedSearchIn(BaseModel):
    name: Annotated[
        str, AfterValidator(_single_line), StringConstraints(min_length=1, max_length=60)
    ]
    filters: Search


class SavedSearchOut(BaseModel):
    id: int
    name: str
    filters: Search
    # When they last opened the new jobs in it, and how many came since.
    looked_at: datetime
    new_jobs: int


class SavedSearchesOut(BaseModel):
    items: list[SavedSearchOut]
    # How many someone can keep.
    most: int


class LookIn(BaseModel):
    # A link or the text of an ad: whatever someone typed, pasted or shared.
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200_000)]
    # The same text with its formatting, when the browser had it.
    html: Annotated[str | None, Field(max_length=1_500_000)] = None
    # The page with the list that a link was picked from. Some have the whole ads in their data.
    listed_on: Annotated[str | None, Field(max_length=4000)] = None


class PageIn(BaseModel):
    """A page the way someone's own browser shows it."""

    url: Annotated[str, StringConstraints(strip_whitespace=True, min_length=8, max_length=4000)]
    html: Annotated[str, Field(max_length=3_000_000)]


class ContactIn(BaseModel):
    name: Text120 = None
    role: Text120 = None
    email: Email = None
    phone: Phone = None


class JobFactsIn(BaseModel):
    """What someone says about a job that they add."""

    title: Annotated[
        str, AfterValidator(_single_line), StringConstraints(min_length=2, max_length=200)
    ]
    company: Annotated[
        str, AfterValidator(_single_line), StringConstraints(min_length=1, max_length=120)
    ]
    location: Text160 = None
    work_mode: WorkMode | None = None
    employment_type: EmploymentType | None = None
    closes_on: date | None = None
    # In their own words, such as "4500-5200 €/month".
    salary: Text120 = None
    contacts: Annotated[list[ContactIn], Field(max_length=MOST_CONTACTS)] = []
    url: JobAddress = None


class JobIn(JobFactsIn):
    published_on: date | None = None
    # The ad, as we found it.
    html: Annotated[str, Field(min_length=1, max_length=1_000_000)]


class FoundAdOut(BaseModel):
    """What we could find out about a job, to look at and correct. What isn't certain is left
    out."""

    title: str | None
    company: str | None
    location: str | None
    work_mode: WorkMode | None
    employment_type: EmploymentType | None
    published_on: date | None
    closes_on: date | None
    salary: str | None
    contacts: list[ContactOut]
    # The ad's own words about the last day to apply and the pay.
    closing_text: str | None
    salary_text: str | None
    html: str
    # The page says that the job isn't open any more.
    closed: bool


class OtherJobOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    title: str
    url: str


class LookOut(BaseModel):
    """What we make of a link, a text, a page or a file."""

    ad: FoundAdOut | None
    # Without an ad it's the job itself, which is here now. With one it's a job that's probably
    # the same.
    job: JobSummaryOut | None
    # Where the ad is.
    url: str | None
    # Why there's no ad, and the same in words for people.
    why: WhyNoAd | None
    said: str | None
    # The jobs on a page that has a list of them.
    jobs: list[OtherJobOut]
    # The model that copied the words out of a picture. It can have misread one.
    copied_by: str | None


class CompanyOut(BaseModel):
    """An employer whose job board we read."""

    id: int
    slug: str
    name: str
    ats: str
    # Where people see the board.
    page: str
    open_jobs: int
    last_success_at: datetime | None
    # Why the last read didn't work, if it didn't.
    last_error: str | None


class CompanyIn(BaseModel):
    # The address of its job board, or of anything on it.
    url: Annotated[str, StringConstraints(strip_whitespace=True, min_length=10, max_length=2000)]


class CompanyLookIn(BaseModel):
    # An employer's name, or an address.
    what: Annotated[
        str, AfterValidator(_single_line), StringConstraints(min_length=2, max_length=500)
    ]


class OpeningOut(BaseModel):
    title: str
    place: str | None


class FoundCompanyOut(BaseModel):
    """A job board we don't read yet."""

    name: str
    ats: str
    page: str
    # Those that are open to people in Europe.
    open_jobs: int
    examples: list[OpeningOut]


class CompanyLookOut(BaseModel):
    # What we read already.
    known: list[CompanyOut]
    found: list[FoundCompanyOut]


# Applications


class NextStep(BaseModel):
    """What someone has to do next: "Interview with Laura", and when."""

    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]
    on: date | None = None


# "13:00", on the person's own clock.
Clock = Annotated[time, PlainSerializer(lambda at: at.strftime("%H:%M"), return_type=str)]


class InterviewIn(BaseModel):
    """What an invitation says."""

    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
    on: date
    at: Clock | None = None
    kind: InterviewKind | None = None
    minutes: Annotated[int, Field(ge=5, le=600)] | None = None
    # An address, or the link to the call.
    place: Annotated[str | None, Field(max_length=1000), AfterValidator(_blank_to_none)] = None
    people: Annotated[
        list[
            Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
        ],
        Field(max_length=10),
    ] = []
    notes: Annotated[str | None, Field(max_length=2000), AfterValidator(_blank_to_none)] = None

    @field_validator("at")
    @classmethod
    def _to_the_minute(cls, at: time | None) -> time | None:
        return at and at.replace(second=0, microsecond=0, tzinfo=None)


class InterviewOut(BaseModel):
    id: uuid.UUID
    name: str
    on: date
    at: Clock | None
    kind: InterviewKind | None
    minutes: int | None
    place: str | None
    people: list[str]
    notes: str | None
    over: bool


class InvitationIn(BaseModel):
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=20_000)]


class MomentOut(BaseModel):
    """A day and a time that an invitation names."""

    model_config = ConfigDict(from_attributes=True)

    on: date
    at: Clock | None
    minutes: int | None


class InvitationOut(BaseModel):
    """What we found in an invitation. Nothing of it is kept."""

    model_config = ConfigDict(from_attributes=True)

    name: str | None
    kind: InterviewKind | None
    # More than one when they offer several times.
    moments: list[MomentOut]
    place: str | None
    people: list[str]
    notes: str | None
    # "They wrote 13:00 CET, which is 14:00 for you."
    remarks: list[str]


class HelpOut(BaseModel):
    """Something for an answer. "say" is ready to be said, "profile" and "ad" are lines from
    there, "yours" is what the person said somewhere before, and "you" is what only they know."""

    model_config = ConfigDict(from_attributes=True)

    kind: Literal["say", "profile", "ad", "yours", "you"]
    # "What you've done"
    label: str
    text: str
    where: str | None


class RemarkOut(BaseModel):
    """What someone hears about an answer they've practised."""

    kind: RemarkKind
    text: str
    # Their own words, or a line of their profile.
    quote: str | None = None


class TryOut(BaseModel):
    """An answer they've practised."""

    id: uuid.UUID
    # The question, or the one that came after it.
    asked: str
    answer: str
    # How long they spoke. Null when they typed.
    seconds: int | None
    remarks: list[RemarkOut]
    # What they'd be asked next.
    next_question: str | None
    # The model that had a part in the remarks, if one did.
    made_by: str | None
    created_at: datetime


class InterviewQuestionOut(BaseModel):
    """What may come up, or what the person wants to ask."""

    id: uuid.UUID
    topic: QuestionTopic
    question: str
    then_ask: str | None
    # The line of the ad that brings it up, or our own reason, which has no `where`.
    why: "SourceLineOut | None"
    outline: list[HelpOut]
    notes: str
    # Whether they're done with it, whether it's on the page for the day, and whether someone has
    # really asked it.
    ready: bool
    chosen: bool
    asked: bool
    # Nobody practises their notice period.
    can_practise: bool
    # What an answer could be kept as on their profile, when they haven't told about it there.
    story: StoryTopic | None
    # The oldest first.
    tries: list[TryOut]


class KeyPointOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    text: str
    where: str | None


class GoodToKnowOut(BaseModel):
    """A rule that helps, and who says so."""

    model_config = ConfigDict(from_attributes=True)

    title: str
    text: str
    source: str | None
    url: str | None


class TakeAlongOut(BaseModel):
    """A document of theirs to have on paper."""

    id: uuid.UUID
    label: str
    pages: int


class PreparationOut(BaseModel):
    """Everything for the interviews of an application, with the profile as it is now."""

    # "writing" while a model words the questions. They're there already.
    status: Literal["none", "writing", "ready"]
    # Why the questions are in the plain words of the rules.
    problem: Problem | None
    retry_at: datetime | None
    made_by: str | None
    # What the next talk is mostly about, when its name tells. The questions are in that order.
    focus: InterviewFocus | None
    questions: list[InterviewQuestionOut]
    # Those they could ask.
    for_them: list[InterviewQuestionOut]
    # What to get across, and whether they've written it themselves.
    points: list[KeyPointOut]
    own_points: bool
    # What to say about something that the ad insists on and the profile doesn't show.
    gap: str | None
    good_to_know: list[GoodToKnowOut]
    # Null unless the next interview is in person.
    take_along: list[TakeAlongOut] | None
    # Whether there's a model that can write down what someone says.
    can_hear: bool
    practice_left: int
    practice_a_day: int


Points = Annotated[
    list[Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=400)]],
    Field(max_length=5),
]


class PreparationChange(BaseModel):
    # Null brings back what the rules chose.
    points: Points | None


InterviewQuestionText = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=2, max_length=500)
]


class InterviewQuestionIn(BaseModel):
    question: InterviewQuestionText
    # For them, and not for the person.
    for_them: bool = False
    # Someone has really asked it.
    asked: bool = False


class InterviewQuestionChange(BaseModel):
    """Only what's there changes. The words can only change in a question of their own."""

    question: InterviewQuestionText | None = None
    notes: Annotated[str, StringConstraints(strip_whitespace=True, max_length=4000)] | None = None
    ready: bool | None = None
    chosen: bool | None = None
    asked: bool | None = None


class TryIn(BaseModel):
    answer: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=8000)]
    seconds: Annotated[int, Field(ge=1, le=600)] | None = None
    # When it answers the question that came after the last answer.
    asked: InterviewQuestionText | None = None


class HeardOut(BaseModel):
    """What someone said in a recording. The recording is gone by now."""

    text: str
    seconds: int


class SpokenOut(BaseModel):
    """One way to answer a question, from what the profile says."""

    text: str
    # What in it nothing backs up.
    doubts: list[str]
    # What only the person can tell, when the profile has nothing on it.
    asks: str | None
    made_by: str | None


class LetterStandingOut(BaseModel):
    """How far the cover letter is."""

    model_config = ConfigDict(from_attributes=True)

    state: Literal["writing", "draft", "approved"]
    # When it was approved, or else when it last changed.
    at: datetime


class NudgeOut(BaseModel):
    """Something on the board that slips, and what to do about it."""

    model_config = ConfigDict(from_attributes=True)

    kind: NudgeKind
    # To put it off with.
    key: str
    # "No answer yet from Example Oy"
    title: str
    # "You applied for Data Engineer 16 days ago."
    text: str
    # What it's about: an application, or an employer whose jobs they keep turning down.
    application_id: uuid.UUID | None
    employer: str | None


class NotNowIn(BaseModel):
    key: Annotated[str, StringConstraints(min_length=1, max_length=200)]


class CvStandingOut(BaseModel):
    """How far the CV for a job is."""

    model_config = ConfigDict(from_attributes=True)

    # "open" while there are suggestions to look at.
    state: Literal["writing", "open", "ready"]
    at: datetime


class ApplicationOut(ApplicationRefOut):
    job: JobSummaryOut
    applied_on: date | None
    next: NextStep | None
    # The one that comes next.
    interview: InterviewOut | None
    letter: LetterStandingOut | None
    cv: CvStandingOut | None
    # How many questions of the employer's form have an answer.
    answers: int
    # When it came to this stage.
    moved_at: datetime


class ApplicationListOut(BaseModel):
    # The one that moved last comes first.
    items: list[ApplicationOut]


class EventOut(BaseModel):
    """Something that happened to an application, or a note."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    kind: Literal["stage", "note", "letter", "answer", "cv"]
    stage: Stage | None
    outcome: Outcome | None
    text: str | None
    by_agent: bool
    at: datetime
    edited_at: datetime | None


class ApplicationDetailOut(ApplicationOut):
    # Where to send it: the employer's form, or else the ad.
    apply_url: str | None
    # Those that are over too, in the order they're held.
    interviews: list[InterviewOut]
    # The newest first.
    events: list[EventOut]


class ApplicationIn(BaseModel):
    """What to change. Whatever is left out stays as it is."""

    stage: Stage | None = None
    # How it ended. Closing an application needs one.
    outcome: Outcome | None = None
    applied_on: date | None = None
    # Null when there's nothing to do for now.
    next: NextStep | None = None

    @model_validator(mode="after")
    def _closed_somehow(self) -> Self:
        if (self.stage == "closed") != (self.outcome is not None):
            raise ValueError("Say how it ended when you close it, and only then")
        return self


class NoteIn(BaseModel):
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)]


# Letters and answers

Body = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=8000)]
SentenceText = Annotated[str, StringConstraints(min_length=1, max_length=2000)]


class TypoOut(BaseModel):
    """A word that looks wrong, and what was probably meant, the likeliest first."""

    model_config = ConfigDict(from_attributes=True)

    word: str
    meant: list[str]
    # The same in a sentence: "“recieved” looks like a typo."
    what: str


class TypoIn(BaseModel):
    """A typo, and which of the words in `meant` it should be."""

    word: str = Field(min_length=1, max_length=200)
    meant: str = Field(min_length=1, max_length=200)


class CheckedSentenceOut(BaseModel):
    text: str
    # What it claims that nothing backs up, in plain words. The person can vouch for it.
    doubts: list[str]
    vouched: bool
    # Skills in the doubts that could go on the profile, if it's true.
    skills: list[str]
    # What sounds like a machine wrote it, and typos. The person can keep it.
    habits: list[str]
    typos: list[TypoOut]
    kept: bool
    # The lines it rests on, copied from the ad and the profile.
    ad: list[SourceLineOut]
    profile: list[SourceLineOut]


class TextLineOut(BaseModel):
    kind: LineKind
    # Whether an empty line comes before it.
    gap: bool
    sentences: list[CheckedSentenceOut]


class ChangedSentenceOut(BaseModel):
    was: str
    # Empty when it was left out.
    now: str
    why: list[str]


class WritingStepOut(BaseModel):
    kind: StepKind
    title: str
    status: Literal["working", "done", "failed"]
    # What came of it: "2 say more than your profile or the ad."
    found: str | None
    changes: list[ChangedSentenceOut]
    made_by: str | None
    milliseconds: int


class EarlierAnswerOut(BaseModel):
    """What the person told another employer who asked the same."""

    model_config = ConfigDict(from_attributes=True)

    question: str
    body: str
    company: str
    at: datetime


class VersionOut(BaseModel):
    """What there is to know about the version before."""

    tone: VoiceName | None
    opens: Opening | None
    made_by: str | None
    was_approved: bool


class TextOut(BaseModel):
    """A letter, or an answer to a question in a form, with what the checks found."""

    id: uuid.UUID
    kind: Literal["letter", "answer"]
    question: str | None
    # How long the answer can be, spaces included.
    max_chars: int | None
    # Why no model should answer this: "Only you know what you'd like to earn."
    only_you: str | None
    # What a model needs to hear before it can answer.
    asks: str | None
    # What the question wants them to tell about, such as a mistake, when they haven't yet on their
    # profile. Their words could be kept there for other questions like it.
    story: StoryTopic | None
    # Only while there's no answer yet.
    earlier: EarlierAnswerOut | None
    # What the person said about this job for it to build on.
    own_words: str | None
    short: bool
    # How it's meant to sound and what a letter begins with: what they do, the closest work, or
    # why the person wants this job. Neither is known for a text that no model wrote.
    tone: VoiceName | None
    opens: Opening | None
    status: Literal["writing", "draft", "approved", "failed"]
    body: str
    # What it's written in, for whoever has the page read to them.
    language: PaperLanguage
    lines: list[TextLineOut]
    words: int
    chars: int
    # Whether the ad and the profile can say if it's true. They can't for what only the person
    # knows, and our checks only read English.
    checked: bool
    # How many sentences have an open question about what they claim, about how they sound, and
    # about a typo.
    in_doubt: int
    could_be_plainer: int
    misspelt: int
    # About the whole of it: "It has 340 words. ..."
    advice: list[str]
    # How it was written. Empty when the person wrote it.
    steps: list[WritingStepOut]
    made_by: str | None
    # Why there's nothing new, and when a model is free again.
    problem: Problem | None
    retry_at: datetime | None
    # To compare it with, or to go back to. GET it from `/texts/{text_id}/previous`.
    before: VersionOut | None
    approved_at: datetime | None
    updated_at: datetime


class TakeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    tone: VoiceName
    opens: Opening


class RecordedLetterOut(BaseModel):
    """In the demo: a letter that a visitor can watch being written, and in which ways."""

    application_id: uuid.UUID
    company: str
    takes: list[TakeOut]


class SuitsOut(BaseModel):
    """The tone that goes with the ad, and why: "It's a senior role, where results come first." """

    model_config = ConfigDict(from_attributes=True)

    tone: ToneName
    why: str


class TextsOut(BaseModel):
    letter: TextOut | None
    # The draft is from a model that only stood in, and one that writes better has time now.
    better_writer: bool
    # The oldest question first.
    answers: list[TextOut]
    # False while there's no work on the profile to write about.
    can_write: bool
    suits: SuitsOut
    # What a new text gets when they pick no other, and whether there's enough of their own to
    # write like them.
    usual_tone: VoiceName
    has_own_tone: bool
    letters_left: int
    letters_a_day: int
    answers_left: int
    answers_a_day: int
    recorded: RecordedLetterOut | None = None


class LetterIn(BaseModel):
    own_words: Text2000 = None
    short: bool = False
    # Without one it's their usual tone.
    tone: VoiceName | None = None
    opens: Opening = "them"
    # Two drafts that begin differently. The first is the version before the second, and each
    # counts as one of the day's letters.
    two: bool = False


class QuestionIn(BaseModel):
    question: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=2, max_length=1000)
    ]
    max_chars: Annotated[int | None, Field(ge=20, le=10_000)] = None


class AnswerIn(BaseModel):
    """What the person would say, for an answer to build on."""

    own_words: Text2000 = None
    tone: VoiceName | None = None


class BodyIn(BaseModel):
    body: Body


class DecisionIn(BaseModel):
    """What to do about a sentence: "vouch" for what it claims, "keep" it the way it sounds,
    "reopen" either, or "remove" it."""

    sentence: SentenceText
    decision: Decision


class SentenceTypoIn(TypoIn):
    sentence: SentenceText


class MixIn(BaseModel):
    """Paragraphs of a letter and of the version before it, in their new order. The greeting and
    the end come from the version that the first one is from."""

    paragraphs: Annotated[
        list[Annotated[str, StringConstraints(min_length=1, max_length=4000)]],
        Field(min_length=1, max_length=20),
    ]


class SayAgainIn(BaseModel):
    sentence: SentenceText
    # What to change about it, in the person's own words.
    wish: Annotated[str | None, Field(max_length=300), AfterValidator(_blank_to_none)] = None


# How someone writes


class ToneOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    name: ToneName
    title: str
    says: str
    suits: str
    # The same piece of work in each of them.
    example: str


class SampleOut(BaseModel):
    """A text of their own."""

    id: uuid.UUID
    title: str
    text: str
    words: int
    created_at: datetime


class MannerOut(BaseModel):
    """What we counted in their texts, before they put anything right."""

    model_config = ConfigDict(from_attributes=True)

    words: int
    sentences: int
    # Words in the sentence in the middle, and what we call that.
    usual: int
    length: Length
    # Whether they write "I'm". None when there was no place for it.
    contracts: Contracts | None
    # Whether they begin sentences with "And" or "But", ask questions, and so on.
    links: bool
    asks: bool
    exclaims: bool
    dashes: bool
    favourites: list[str]
    spelling: Spelling | None
    greeting: str | None
    goodbye: str | None


class PassageOut(BaseModel):
    text: str
    # Whether a model gets to read it.
    used: bool


class WritingOut(BaseModel):
    """How someone writes, and how their letters should sound."""

    tones: list[ToneOut]
    choices: WritingChoices
    # What a new letter gets when they pick no other tone. "ad" is whatever suits the ad.
    usual: ToneChoice
    # The oldest first.
    samples: list[SampleOut]
    samples_at_most: int
    # About how many more words in whole sentences we need before we can tell anything.
    words_missing: int
    found: MannerOut | None
    # The tone that comes closest to it.
    closest: ToneName | None
    # Out of these they can pick what a model reads.
    passages: list[PassageOut]


class SampleIn(BaseModel):
    title: Text80 = None
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60_000)]


# CVs


class DiffPartOut(BaseModel):
    """A piece of a text that stays, goes or comes. Join them with spaces."""

    model_config = ConfigDict(from_attributes=True)

    kind: PartKind
    text: str


class CvChangeOut(BaseModel):
    """Something to change on a CV for one job."""

    id: str
    kind: ChangeKind
    state: ChangeState
    # One text, or a list in its order.
    before: list[str]
    after: list[str]
    # Before and after in one, for a text.
    diff: list[DiffPartOut]
    why: str | None
    # The lines of the ad it answers.
    ad: list[SourceLineOut]
    # What only the person can tell: "Your profile doesn't say CI/CD. Is that what this was?"
    doubts: list[str]
    # Whether it's the person's own.
    by_hand: bool


class CvTextOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    text: str
    # The change that has its place here, whatever its state.
    change: str | None


class CvEntryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    key: str
    title: str
    # "Stromwerk Energy, Berlin"
    place: str
    # The months it lasted, or a year.
    when: str
    url: str | None
    lines: list[CvTextOut]
    # The changes to the order of its lines, and to whether it's on this CV at all. `put_on` is for
    # one that isn't on their CV otherwise.
    order: str | None
    left_out: str | None
    put_on: str | None


class CvSectionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    kind: ItemKind
    heading: str
    entries: list[CvEntryOut]
    order: str | None


class CvOwnSectionOut(BaseModel):
    """Interests, references or whatever else has a heading of their own."""

    model_config = ConfigDict(from_attributes=True)

    key: str
    heading: str
    lines: list[str]
    # The changes to whether it's on this CV at all.
    left_out: str | None
    put_on: str | None


class NotOnItOut(BaseModel):
    """Something on the profile that they keep off their CV, and that could be on this one."""

    model_config = ConfigDict(from_attributes=True)

    key: str
    name: str


class CvDocumentOut(BaseModel):
    """Someone's profile as a CV. Their name and how to reach them come from the profile."""

    model_config = ConfigDict(from_attributes=True)

    headline: CvTextOut
    summary: CvTextOut
    skills: list[str]
    skills_change: str | None
    sections: list[CvSectionOut]
    # "English (C1)"
    languages: list[str]
    # What stands above these two on paper.
    skills_heading: str
    languages_heading: str
    own_sections: list[CvOwnSectionOut]
    not_on_it: list[NotOnItOut]
    # What the person wrote it in, and what our own words on it are in, such as the headings.
    written: PaperLanguage
    language: PaperLanguage


class CvOut(BaseModel):
    """The CV for one job, with what to change on it."""

    status: Literal["none", "writing", "ready"]
    # As it'd be with everything that isn't skipped.
    cv: CvDocumentOut
    # From the top of the CV to the bottom.
    changes: list[CvChangeOut]
    open: int
    accepted: int
    # How many skills aren't on it, because their design has only so many.
    skills_left_out: int
    # What the ad insists on and the profile doesn't show.
    # Each is one thing, and any of its skills would do: "Go" or "Rust".
    gaps: list[list[str]]
    # Whether there's anything on the profile yet.
    can_write: bool
    # Whether a model may suggest other words. It writes English, so the CV has to be in it.
    new_wordings: bool
    steps: list[WritingStepOut]
    made_by: str | None
    problem: Problem | None
    retry_at: datetime | None
    left: int
    a_day: int
    updated_at: datetime | None


class NoticeOut(BaseModel):
    """Something that people would miss in a CV, or stumble over."""

    model_config = ConfigDict(from_attributes=True)

    # The same for as long as it's about the same thing.
    key: str
    what: str
    why: str
    # Where to see to it: "design" is the page for that, and the others are places on the profile
    # page, such as "about-phone", "skills" and "experience-2-points". And what a link there says.
    where: str
    do: str
    # They said that it's fine the way it is.
    left: bool
    # For a typo: the word the way it's written there, and what they may have meant.
    word: str | None
    meant: list[str]


class NoticesOut(BaseModel):
    # What matters most comes first.
    notices: list[NoticeOut]


class NoticeLeftIn(BaseModel):
    key: str = Field(min_length=1, max_length=200)
    left: bool


class CvLengthOut(BaseModel):
    """How long the CV for one job is, with what was accepted and the way they like it to look."""

    pages: int
    # As many as they want, when they've said so. It takes more when that can't be done.
    at_most: int | None


class TypefaceOut(BaseModel):
    # What "normal" is for it, in points.
    size: float
    small_caps: bool


class CvPieceOut(BaseModel):
    """A job, a project or a section of their own, which can be on their CV or not."""

    key: str
    part: CvPart
    name: str
    # The employer or the school, to tell two of the same name apart, and how old it is.
    about: str
    start_date: str | None
    end_date: str | None
    is_current: bool
    on_cv: bool


class DesignOut(BaseModel):
    """What someone's CV and letters look like, and what there is to choose from."""

    choices: Choices
    # What each style has when they choose nothing else.
    styles: dict[StyleName, Design]
    typefaces: dict[TypefaceName, TypefaceOut]
    colours: dict[ColourName, str]
    # Every part of a CV in the order theirs has when they don't change it, and those that have
    # something in them.
    usual_order: list[CvPart]
    parts: list[CvPart]
    # Whether there's a summary, which always comes first, and what's in the parts that someone
    # can leave things out of.
    summary: bool
    pieces: list[CvPieceOut]
    # What each part is called when they don't call it something else.
    headings: dict[PaperLanguage, dict[Headed, str]]
    # What the CV they uploaded calls the parts, in its language, when that's something else.
    uploaded_headings: dict[PaperLanguage, dict[Headed, str]]
    # How many skills there are to choose from.
    skills: int
    # What they wrote their profile in, as far as we can tell.
    language: PaperLanguage
    # The one they drew, if they did.
    signature: Ink | None
    # What a CV for a job would be called, for each choice.
    file_names: dict[FileNames, str]


class PaperIn(BaseModel):
    """One of their documents."""

    show: Literal["cv", "letter"] = "cv"
    # The CV or the letter for this job. Without it, their profile or the letter they worked on
    # last.
    application: uuid.UUID | None = None


class PreviewIn(PaperIn):
    choices: Choices


class ReadingIn(PaperIn):
    # Without any, it's the design they saved.
    choices: Choices | None = None


class PreviewOut(BaseModel):
    # A PNG of each page, in base64.
    pages: list[str]
    # Of the text, in points.
    size: float
    # Set closer than they chose, so that it takes fewer pages.
    tighter: bool
    # Whether it takes no more pages than they want.
    fits: bool
    # It doesn't fit, or only in small type, and what they take off their CV would help.
    crowded: bool
    # How many pages would suit this CV better, when they haven't said how many they want.
    advice: Advice | None
    # There's next to nothing on the last page.
    nearly_empty: bool
    # Characters that the typefaces don't have.
    left_out: list[str]
    # Headings that employers' software may not know.
    odd_headings: list[str]
    # Whose it is, what it is and who it's for.
    title: str
    # The application it's for, if it's for one.
    application: uuid.UUID | None
    # It's the made-up person's, because they have none yet.
    example: bool


class SpareOut(BaseModel):
    """Something that a CV could do without."""

    model_config = ConfigDict(from_attributes=True)

    # The same as in `DesignOut.pieces`.
    key: str
    why: str


class ShorterOut(BaseModel):
    # What to take off so that it fits on so many pages. Empty when that wouldn't be enough.
    pages: int
    spare: list[SpareOut]


class ReadingOut(BaseModel):
    # What software gets out of the PDF, and how much of what's on paper is in that.
    text: str
    parts: list[Found]
    # The same document for a form that wants text, with every point in one line.
    plain: str


class CvDecisionIn(BaseModel):
    state: ChangeState


class CvWordingIn(BaseModel):
    """What the person wants the CV for one job to say."""

    kind: TextKind
    # For a line, what it says on the profile.
    line: str = ""
    # Empty to do without it.
    text: Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)]

    @model_validator(mode="after")
    def only_the_summary_has_more_than_one_line(self) -> Self:
        if self.kind != "summary":
            self.text = " ".join(self.text.split())
        return self


class CvEntryIn(BaseModel):
    left_out: bool


class CvEntriesIn(CvEntryIn):
    keys: list[str] = Field(min_length=1, max_length=200)


# Insights


class AskedSkillOut(BaseModel):
    """A skill that jobs within reach ask for as a must."""

    model_config = ConfigDict(from_attributes=True)

    skill: str
    asked_by: int
    known: bool
    # The skill of theirs that brings it along, when their profile doesn't name it.
    through: str | None


class SkillGapOut(BaseModel):
    """A skill they lack, and how many more jobs would be strong matches with it."""

    model_config = ConfigDict(from_attributes=True)

    skill: str
    asked_by: int
    opens: int


class LanguageGapOut(BaseModel):
    """A language they don't speak well enough, and how many more jobs would be within reach
    and strong matches with it."""

    model_config = ConfigDict(from_attributes=True)

    code: LanguageCode
    jobs: int
    strong: int


class FinnishSplitOut(BaseModel):
    """How many jobs need Finnish, call it a plus or don't ask for it."""

    needed: int
    plus: int
    not_asked: int


class EmployerOut(BaseModel):
    """An employer with jobs that fit."""

    model_config = ConfigDict(from_attributes=True)

    name: str
    # Null for one whose ad they added themselves.
    slug: str | None
    strong: int
    possible: int


class MarketOut(BaseModel):
    """What the open jobs within someone's reach ask for: those in their places and their line
    of work, at their level and in languages they speak."""

    model_config = ConfigDict(from_attributes=True)

    open_jobs: int
    jobs: int
    strong: int
    possible: int
    # The most asked for come first.
    skills: list[AskedSkillOut]
    # The ones that would help most come first.
    to_learn: list[SkillGapOut]
    languages: list[LanguageGapOut]
    # Also counts the jobs that only a language keeps out of reach.
    finnish: FinnishSplitOut
    employers: list[EmployerOut]


class WaitOut(BaseModel):
    """An application that nobody has answered."""

    model_config = ConfigDict(from_attributes=True)

    application_id: uuid.UUID
    title: str
    employer: str
    days: int


class ProgressOut(BaseModel):
    """How many jobs got this far or further, and how long employers took to answer."""

    model_config = ConfigDict(from_attributes=True)

    saved: int
    applied: int
    interviews: int
    offers: int
    answered: int
    # Null until somebody has answered.
    usual_days: int | None
    waiting: int
    longest: WaitOut | None


class InsightsOut(BaseModel):
    # Null while the profile has nothing to compare.
    market: MarketOut | None
    progress: ProgressOut


class HealthOut(BaseModel):
    status: Literal["ok"]
    version: str
    environment: str


class DatabaseHealthOut(BaseModel):
    status: Literal["ok"]


class SchedulerHealthOut(BaseModel):
    status: Literal["ok"]
    last_run: datetime


class EmailsHealthOut(BaseModel):
    status: Literal["ok"]


# The agent


class GoalIn(BaseModel):
    # Some links are long.
    goal: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=1_000)]
    # The chat to go on with. Without one, the goal starts a new chat.
    chat_id: uuid.UUID | None = None


class ReplyIn(BaseModel):
    """A yes or no to a step that asked for it."""

    step: int
    approved: bool
    # The jobs they ticked, when it's about saving jobs. Null for all of them.
    jobs: Annotated[list[int], Field(max_length=20)] | None = None
    comment: Annotated[str | None, Field(max_length=300), AfterValidator(_blank_to_none)] = None


class JobRefOut(BaseModel):
    id: int
    title: str
    company: str
    # The person's application for it, when it's on their board now.
    application_id: uuid.UUID | None


class NotedJobOut(BaseModel):
    job: JobSummaryOut
    # What the agent says about it. Every sentence has been held to the ad and the profile.
    note: str


class NewJobOut(BaseModel):
    """A job from a link that the person gave the agent, before it's added."""

    title: str
    company: str
    location: str | None
    work_mode: WorkMode | None
    employment_type: EmploymentType | None
    closes_on: date | None
    salary: str | None
    # Where its ad is. Null when the address is too long to keep.
    url: str | None
    # Whether it goes on their board as well.
    save: bool


class ProposalOut(BaseModel):
    """What the agent would change if the person says yes."""

    # The jobs to save. Empty when it's about something else.
    jobs: list[NotedJobOut]
    # "Hide jobs at Canonical", for a change to the preferences.
    changes: list[str]
    # The job to add.
    new_job: NewJobOut | None


class StepOut(BaseModel):
    position: int
    # The tool, or "wait" when every model was busy.
    kind: Literal[
        "search_jobs",
        "read_jobs",
        "pick_jobs",
        "skill_gaps",
        "read_profile",
        "list_applications",
        "draft_cover_letter",
        "suggest_cv_changes",
        "prepare_interview",
        "open_link",
        "add_job",
        "save_jobs",
        "update_application",
        "change_preferences",
        "wait",
    ]
    title: str
    # The agent's reason, in its own words.
    why: str | None
    # What came of it: "14 jobs, 7 strong and 3 possible". A line for each part of a letter.
    found: str | None
    status: StepStatus
    jobs: list[JobRefOut]
    # Only while the step waits for a yes or no.
    proposal: ProposalOut | None
    # The person's own link, when the agent opened it and couldn't make a job of it.
    link: str | None
    # What the person said along with it.
    comment: str | None
    # The model that decided on this step, and the tokens that took. Null for a wait.
    model: str | None
    tokens: int
    # To decide on it and to do it.
    milliseconds: int


class AgentAnswerOut(BaseModel):
    text: str
    jobs: list[NotedJobOut]


RunStatus = Literal["working", "waiting", "done", "stopped", "failed"]


class RunOut(BaseModel):
    """One question to the agent, everything it did, and its answer."""

    id: uuid.UUID
    chat_id: uuid.UUID
    # The daily round, which nobody asked for.
    scheduled: bool
    goal: str
    status: RunStatus
    # The person has asked it to stop, and it will after the step it's on.
    stopping: bool
    steps: list[StepOut]
    answer: AgentAnswerOut | None
    # Why it had to answer before it was done, and when a model is free again.
    cut_short: Literal["models_busy", "models_missing", "time"] | None
    retry_at: datetime | None
    models: list[str]
    # All tokens it read and wrote. Models charge less for the ones they had seen before.
    tokens: int
    cached_tokens: int
    # Time at work, without the wait for a yes or no.
    milliseconds: int
    created_at: datetime
    finished_at: datetime | None


class ChatOut(BaseModel):
    """A goal and the questions that followed it."""

    id: uuid.UUID
    runs: list[RunOut]


class ChatRefOut(BaseModel):
    id: uuid.UUID
    # Whether it began with a daily round.
    scheduled: bool
    # The goal it began with.
    goal: str
    # How its last run stands.
    status: RunStatus
    questions: int
    tokens: int
    created_at: datetime
    updated_at: datetime


class PickOut(NotedJobOut):
    # Whether the job came in lately. The others have been open for a while.
    new: bool


class PicksOut(BaseModel):
    """What today's round picked, without the jobs they've turned down since."""

    # To ask the agent about them.
    chat_id: uuid.UUID
    # "2 new jobs fit you, and 1 that has been open for a while."
    text: str
    # "Looked through 1,396 open jobs"
    looked: str
    # How many it picked. `jobs` leaves out those that have closed since, or were turned down.
    picked: int
    jobs: list[PickOut]
    created_at: datetime


class NextRoundOut(BaseModel):
    # None when it's under way, or begins within the next minute.
    at: datetime | None
    # Whether they get what it picks by email too.
    by_email: bool


class AgentOut(BaseModel):
    """What the Agent page starts with."""

    # The latest first.
    chats: list[ChatRefOut]
    suggestions: list[str]
    runs_left: int
    runs_a_day: int
