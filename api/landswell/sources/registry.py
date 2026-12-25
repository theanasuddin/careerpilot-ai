"""One place to look up the connector for an ATS."""

from landswell.sources.ashby import AshbySource
from landswell.sources.base import Ats, JobSource
from landswell.sources.greenhouse import GreenhouseSource
from landswell.sources.lever import LeverSource
from landswell.sources.recruitee import RecruiteeSource
from landswell.sources.teamtailor import TeamtailorSource

SOURCES: dict[Ats, JobSource] = {
    "greenhouse": GreenhouseSource(),
    "lever": LeverSource(),
    "ashby": AshbySource(),
    "recruitee": RecruiteeSource(),
    "teamtailor": TeamtailorSource(),
}


def source_for(ats: Ats) -> JobSource:
    return SOURCES[ats]
