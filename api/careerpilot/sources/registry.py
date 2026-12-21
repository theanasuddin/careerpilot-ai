"""One place to look up the connector for an ATS."""

from careerpilot.sources.ashby import AshbySource
from careerpilot.sources.base import Ats, JobSource
from careerpilot.sources.greenhouse import GreenhouseSource
from careerpilot.sources.lever import LeverSource
from careerpilot.sources.recruitee import RecruiteeSource
from careerpilot.sources.teamtailor import TeamtailorSource

SOURCES: dict[Ats, JobSource] = {
    "greenhouse": GreenhouseSource(),
    "lever": LeverSource(),
    "ashby": AshbySource(),
    "recruitee": RecruiteeSource(),
    "teamtailor": TeamtailorSource(),
}


def source_for(ats: Ats) -> JobSource:
    return SOURCES[ats]
