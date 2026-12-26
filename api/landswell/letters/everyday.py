"""Words that say little, for the rules that compare a letter with an ad and a profile."""

from landswell.llm.grounding import PLAIN, Line, skills_in, stems_of
from landswell.reading.skills import find_skills

# Two lines that share only these aren't about the same work.
SMALL = stems_of(
    """
    the and that this these those with from into onto for you your they their them has have had
    was were are been being can cannot could would should shall will not nor but also both all any
    some such same other than then when where which who what how why its our out off own one two
    over under very more most only just through during after before between across while per via
    """
).keys()

# "So it isn't fluent yet" says one thing.
SAYS_LITTLE = stems_of(
    """
    isn aren wasn weren don doesn didn hasn haven won yet now still really get gets got each every
    everyone everybody everything everywhere nobody anyone anybody
    """
).keys()

# Every employer has these, whether the ad says so or not.
ANY_EMPLOYER = stems_of("boss client clients customer customers office staff user users").keys()
# Words that claim nothing by themselves, whoever says them.
EVERYDAY = stems_of(
    """
    she himself herself myself mine ourselves themselves something somebody anybody anywhere
    everybody everywhere nowhere whatever whenever wherever therefore otherwise neither thus hence
    besides despite except indeed anyway meanwhile afterwards upon toward till according almost
    likely probably mainly partly slightly hardly barely truly totally completely entirely typically
    basically obviously apparently fairly extremely highly normally generally certainly definitely
    immediately shortly somewhat tries tried became brought gave given held hang hung hide hit throw
    threw thrown drop draw drew drawn lie lay stuck sat sitting stood watch wake split spread
    setting settle fill feed hurt survive fight shake shook suppose imagine realise realize assume
    recognise recognize appear belong forget forgot scare afraid fact amount total effect shape
    corner pair stuff row bottom beginning season summer noon afternoon noise eyes feet foot luck
    weird strange funny happy tired alive dead dry wet hot cold warm dark light bright heavy soft
    sharp tight loose thin thick narrow flat tall fast calm rough tiny huge knew special certain
    available impossible obvious unusual unknown equal extra spare separate latest opposite fifth
    sixth seventh eighth ninth tenth eleven twelve thirteen fourteen fifteen sixteen seventeen
    eighteen nineteen twenty thirty forty fifty sixty seventy ninety hundred hundreds thousand
    million dozen cost double speed receive received send sends sent leave leaves saw seen deal
    deals break breaks press respond react return returned taken known gone alone perfect risk
    """
).keys()

# Everyday words, which nobody has to borrow from an ad. Words that would be a claim aren't
# here: production, scale, customers, complex, reliable, independently.
PLAIN_IN_LETTERS = stems_of(
    """
    able accept act active actively actual actually adapt additional address again agree agreed
    ahead aim allow alongside already although always answer anyone anything apart approach april
    attention august autumn aware back bad basic because become before began begin behind believe
    best better beyond big bigger book bored boring both brief broken bug bugs busy buy calls care
    careful carefully carry case catch caught cause chance change changed changes changing check
    checked checks choice choose city class clean clear clearly close closed closely closer
    colleague colleagues comfortable common complete computer connect consider constraint contact
    context continue contribute control conversation core correct couple course curious current
    currently daily date december decide deep define defined definition depend depending describe
    desk detail details did didn didnt difference different difficult direct direction directly
    discuss discussion discussions doc docs document documented documents does doesn doing don done
    down during each earlier early easier easily easy edge effort eight either else email empty end
    ended ends enjoy enjoyed enough entire error errors especially etc evening eventually everyday
    everyone everything exact exactly excited excites exciting exist existing expectation explain
    explained eye face fail failed fails fair familiar far favourite february feedback feel few
    file files final finally find fine finish finished five fix fixed flow focus follow followed
    form forward found four fourth free friday friend friends front full further future gap gaps
    general getting give glad goal goals goes going good got great ground group guess had half hand
    handful hands happen happened hard having head hear heard heart here him his home honest hour
    hours house human idea ideas important individual input inside interested interesting issue
    issues january job july june keep kept key kind large larger later law lead left less let life
    limited line list listen listened lists little live lived lives local logic long longer lost
    lot lots love low lunch machine made main major making march matter matters maybe mean meaning
    measure measured meet meeting meetings memory mention mentioned message met middle mind minute
    minutes miss missing mistake mistakes moment monday money month monthly more morning mostly
    move moved moving name names near nearby nearly necessary need never nice nightly nine nobody
    non note notes nothing notice november number numbers object objective october odd office often
    old older ones ongoing online open opened option options order ordinary original our ours
    outside overall page paper part particular particularly parts passion passionate past path
    patient people perhaps period personal phone pick picked piece pieces place places plain plan
    planned plans play please plenty plus point points position positive possible practical prefer
    prepare prepared present previous problem problems progress promise properly proud prove proved
    proven pull purpose push question questions quick quicker quickly quiet quite raise range rate
    rather reach read reader readers reading ready real really reason reasonable reasons recent
    recently record records regular regularly remain remaining remember remove repeat repeated
    reply request requests rest right room root round routine rule said same saturday save second
    seconds see seem seen self send sending sense sent september server servers seven share shared
    ship shipped short show side sides sign silent simple simpler since single sit site six size
    slow slowly small smaller smooth sometimes somewhere soon sort sound sounds source space speak
    specific spend spent spoke spoken spot spring stage stand start started starts state stay
    stayed step steps stick still stop stopped stops straight style subject successful such
    suddenly suit sunday sure surprise surprised table talk talked talking target team teams tell
    term text thank think thinking third thought three thrilled throughout thursday tidy today told
    tomorrow too took top topic topics touch touched track travel treat trouble true try trying
    tuesday turn twice two typical under unless until update updates usage useful usual usually
    various version versions very via view visit voice wait waiting walk wednesday week weekly went
    whether whole wide winter without woke wonder word words world worry worse worth wrong
    yesterday yet yourself
    """
).keys()


def in_common(sentence: str, line: Line) -> float:
    """How much a sentence and a line are about the same thing. Everyday words count little."""
    shared = (stems_of(sentence).keys() & stems_of(str(line)).keys()) - SMALL
    everyday = len(shared & (PLAIN | PLAIN_IN_LETTERS))
    # What it names, not what comes along: "I haven't used Airflow" says nothing about Python.
    theirs = skills_in(str(line))
    skills = {match.skill.slug for match in find_skills(sentence, about=theirs)} & theirs
    return len(shared) - everyday + everyday / 4 + bool(skills)
