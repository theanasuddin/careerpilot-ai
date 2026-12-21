"""The employers CareerPilot follows from day one.

Each entry is a public job board that needs no key. To add one, find the employer's board
token (the part of the board URL after the ATS host), check the feed answers, and add a
line. The scheduler picks up changes to this list on its next run.
"""

import hashlib
import json
from dataclasses import asdict, dataclass

from careerpilot.sources.base import Ats, Region


@dataclass(frozen=True)
class WatchedCompany:
    slug: str
    name: str
    ats: Ats
    token: str
    country: str
    website: str
    region: Region = "us"


WATCHLIST: tuple[WatchedCompany, ...] = (
    # Finland
    WatchedCompany("wolt", "Wolt", "greenhouse", "wolt", "FI", "https://wolt.com"),
    WatchedCompany("oura", "Oura", "greenhouse", "oura", "FI", "https://ouraring.com"),
    WatchedCompany("smartly", "Smartly", "greenhouse", "smartlyio", "FI", "https://www.smartly.io"),
    WatchedCompany("solita", "Solita", "greenhouse", "solita", "FI", "https://www.solita.fi"),
    WatchedCompany(
        "relex", "RELEX Solutions", "greenhouse", "relex", "FI", "https://www.relexsolutions.com"
    ),
    WatchedCompany("qt", "The Qt Company", "greenhouse", "theqtcompany", "FI", "https://www.qt.io"),
    WatchedCompany(
        "housemarque", "Housemarque", "greenhouse", "housemarque", "FI", "https://housemarque.com"
    ),
    WatchedCompany(
        "meru-health", "Meru Health", "greenhouse", "meruhealth", "FI", "https://www.meruhealth.com"
    ),
    WatchedCompany(
        "yousician", "Yousician", "greenhouse", "yousician", "FI", "https://yousician.com"
    ),
    # Metacore moved its board to Greenhouse's EU site in 2026.
    WatchedCompany(
        "metacore", "Metacore", "greenhouse", "metacore", "FI", "https://metacore.com", region="eu"
    ),
    WatchedCompany(
        "supermetrics",
        "Supermetrics",
        "greenhouse",
        "supermetricsoy",
        "FI",
        "https://supermetrics.com",
        region="eu",
    ),
    WatchedCompany("supercell", "Supercell", "ashby", "supercell", "FI", "https://supercell.com"),
    WatchedCompany("iceye", "ICEYE", "ashby", "iceye", "FI", "https://www.iceye.com"),
    WatchedCompany("hoxhunt", "Hoxhunt", "ashby", "hoxhunt", "FI", "https://hoxhunt.com"),
    WatchedCompany("reaktor", "Reaktor", "ashby", "reaktor", "FI", "https://www.reaktor.com"),
    WatchedCompany("sievo", "Sievo", "ashby", "sievo", "FI", "https://sievo.com"),
    WatchedCompany(
        "siili", "Siili Solutions", "teamtailor", "siili", "FI", "https://www.siili.com"
    ),
    WatchedCompany(
        "visma-finland", "Visma Finland", "teamtailor", "vismafinland", "FI", "https://www.visma.fi"
    ),
    WatchedCompany("enfuce", "Enfuce", "teamtailor", "enfuceoy", "FI", "https://enfuce.com"),
    WatchedCompany(
        "iqm", "IQM Quantum Computers", "teamtailor", "iqm", "FI", "https://meetiqm.com"
    ),
    WatchedCompany("holvi", "Holvi", "teamtailor", "holvi", "FI", "https://www.holvi.com"),
    WatchedCompany("vincit", "Vincit", "teamtailor", "vincitoyj", "FI", "https://www.vincit.com"),
    WatchedCompany("draivi", "Draivi", "teamtailor", "draivimedia", "FI", "https://draivi.com"),
    WatchedCompany("capalo-ai", "Capalo AI", "teamtailor", "capaloai", "FI", "https://capalo.ai"),
    WatchedCompany("simucube", "Simucube", "teamtailor", "simucube", "FI", "https://simucube.com"),
    WatchedCompany("agileday", "Agileday", "teamtailor", "agiledayoy", "FI", "https://agileday.io"),
    WatchedCompany(
        "finnish-design-shop",
        "Finnish Design Shop",
        "teamtailor",
        "finnishdesignshop",
        "FI",
        "https://www.finnishdesignshop.com",
    ),
    WatchedCompany(
        "eficode", "Eficode", "teamtailor", "career.eficode.com", "FI", "https://www.eficode.com"
    ),
    WatchedCompany(
        "fingersoft",
        "Fingersoft",
        "teamtailor",
        "careers.fingersoft.com",
        "FI",
        "https://fingersoft.com",
    ),
    WatchedCompany("happeo", "Happeo", "recruitee", "happeo", "FI", "https://www.happeo.com"),
    # Sympa's careers page links to Teamtailor now; its Recruitee board is empty.
    WatchedCompany("sympa", "Sympa", "teamtailor", "sympa", "FI", "https://www.sympa.com"),
    # Elsewhere in the Nordics
    WatchedCompany(
        "truecaller", "Truecaller", "greenhouse", "truecaller", "SE", "https://www.truecaller.com"
    ),
    WatchedCompany("trustly", "Trustly", "ashby", "trustly", "SE", "https://www.trustly.com"),
    WatchedCompany("legora", "Legora", "ashby", "legora", "SE", "https://legora.com"),
    WatchedCompany("lovable", "Lovable", "ashby", "lovable", "SE", "https://lovable.dev"),
    WatchedCompany("netlight", "Netlight", "lever", "netlight", "SE", "https://www.netlight.com"),
    WatchedCompany(
        "trustpilot", "Trustpilot", "greenhouse", "trustpilot", "DK", "https://www.trustpilot.com"
    ),
    WatchedCompany("pleo", "Pleo", "ashby", "pleo", "DK", "https://www.pleo.io"),
    WatchedCompany("lunar", "Lunar", "ashby", "lunar", "DK", "https://www.lunar.app"),
    WatchedCompany(
        "too-good-to-go",
        "Too Good To Go",
        "ashby",
        "toogoodtogo",
        "DK",
        "https://www.toogoodtogo.com",
    ),
    WatchedCompany("cognite", "Cognite", "greenhouse", "cognite", "NO", "https://www.cognite.com"),
    # Remote-first, with many roles open to people in Europe
    WatchedCompany("gitlab", "GitLab", "greenhouse", "gitlab", "US", "https://about.gitlab.com"),
    WatchedCompany(
        "grafana-labs", "Grafana Labs", "greenhouse", "grafanalabs", "US", "https://grafana.com"
    ),
    WatchedCompany("elastic", "Elastic", "greenhouse", "elastic", "US", "https://www.elastic.co"),
    WatchedCompany(
        "canonical", "Canonical", "greenhouse", "canonical", "GB", "https://canonical.com"
    ),
    WatchedCompany("supabase", "Supabase", "ashby", "supabase", "US", "https://supabase.com"),
    WatchedCompany("mapbox", "Mapbox", "ashby", "mapbox", "US", "https://www.mapbox.com"),
)


def watchlist_hash(entries: tuple[WatchedCompany, ...] = WATCHLIST) -> str:
    """Changes whenever an entry is added, removed or edited."""
    payload = json.dumps([asdict(entry) for entry in entries], sort_keys=True)
    return hashlib.sha256(payload.encode()).hexdigest()


def teamtailor_hosts(entries: tuple[WatchedCompany, ...] = WATCHLIST) -> frozenset[str]:
    """Employer-run Teamtailor domains that a pasted link may point at."""
    return frozenset(e.token for e in entries if e.ats == "teamtailor" and "." in e.token)
