import createClient, { type Middleware } from "openapi-fetch";

import { demoToken } from "@/lib/demo";
import { publicEnv } from "@/lib/env";
import { getSupabase } from "@/lib/supabase/client";

import type { components, paths } from "./schema";

export type Schemas = components["schemas"];
export type Me = Schemas["MeOut"];
export type Profile = Schemas["ProfileOut"];
export type ProfileInput = Schemas["ProfileIn"];
export type Preferences = Schemas["PreferencesOut"];
export type PreferencesInput = Schemas["PreferencesIn"];
export type JobSummary = Schemas["JobSummaryOut"];
export type Job = Schemas["JobOut"];
export type JobList = Schemas["JobListOut"];
export type JobFilterOptions = Schemas["JobFiltersOut"];
/** Filters of the Jobs page that someone keeps, and how many jobs are new in them. */
export type SavedSearch = Schemas["SavedSearchOut"];
export type SavedSearches = Schemas["SavedSearchesOut"];
export type SavedSearchInput = Schemas["SavedSearchIn"];
export type Facet = Schemas["FacetOut"];
export type Company = Schemas["CompanyOut"];
/** A job board we don't read yet, and what a look for an employer brought up. */
export type FoundEmployer = Schemas["FoundCompanyOut"];
export type EmployerLook = Schemas["CompanyLookOut"];
/** What we make of a link, a text, a page or a file that someone gives us to add a job from. */
export type Look = Schemas["LookOut"];
export type FoundAd = Schemas["FoundAdOut"];
/** Someone an ad names for questions. */
export type Contact = Schemas["ContactOut"];
/** What someone says about a job that they add. */
export type JobFactsInput = Schemas["JobFactsIn"];
export type JobInput = Schemas["JobIn"];
export type Requirements = Schemas["RequirementsOut"];
export type JobSkill = Schemas["JobSkillOut"];
export type FullProfile = Schemas["FullProfileOut"];
export type ProfileItem = Schemas["ProfileItemOut"];
export type ProfileItemInput = Schemas["ProfileItemIn"];
export type SpokenLanguage = Schemas["SpokenLanguage"];
export type OwnSection = Schemas["OwnSectionOut"];
export type OwnSectionInput = Schemas["OwnSection"];
export type DocumentSummary = Schemas["DocumentOut"];
export type DocumentDetail = Schemas["DocumentDetailOut"];
export type DocumentList = Schemas["DocumentListOut"];
/** A certificate, a diploma, a reference or a work sample. */
export type Attachment = Schemas["AttachmentOut"];
export type AttachmentKind = Attachment["kind"];
/** With what it can add to the profile, and what of it nobody needs to see. */
export type AttachmentDetail = Schemas["AttachmentDetailOut"];
export type AttachmentList = Schemas["AttachmentListOut"];
/** Something it says that isn't on the profile. */
export type PaperFact = Schemas["PaperFactOut"];
export type AttachmentInput = Schemas["AttachmentIn"];
/** What of it goes on the profile, what doesn't, and what's asked again. */
export type FactsInput = Partial<Schemas["FactsIn"]>;
/** A place on a page, in parts of its width and height. */
export type Spot = Schemas["SpotOut"];
/** What goes out with an application: what the ad asks for, what we'd send, and what's missing. */
export type Pack = Schemas["PackOut"];
export type PackPart = Schemas["PackPartOut"];
export type PackInput = Schemas["PackIn"];
/** A kind of document that an ad can ask for. */
export type Wanted = Schemas["AskOut"]["what"];
export type Draft = Schemas["Draft"];
export type LineRange = Schemas["LineRange"];
export type ReviewedCv = Schemas["ReviewedCvIn"];
export type Match = Schemas["MatchOut"];
export type Breakdown = Schemas["BreakdownOut"];
export type Explanation = Schemas["ExplanationOut"];
export type RequirementLine = Schemas["RequirementLineOut"];
export type FeedbackInput = Schemas["FeedbackIn"];
export type BestMatches = Schemas["BestMatchesOut"];
/** What the scout picked for someone today. */
export type Picks = Schemas["PicksOut"];
export type Scoring = Schemas["ScoringOut"];
export type ScoringInput = Schemas["ScoringIn"];
/** Something everyone gets so much of per day. */
export type Share = Schemas["ShareOut"];
/** What one language model did in the last 24 hours, for everyone together. */
export type ModelUse = Schemas["ModelUseOut"];
/** Which model someone wants for what, and the account that pays for the ones that aren't free. */
export type ModelChoices = Schemas["ModelChoicesOut"];
export type WorkKind = ModelChoices["work"][number]["kind"];
/** One of the free models that everyone here shares. */
export type SharedModel = Schemas["SharedModelOut"];
export type ModelAccount = Schemas["ModelAccountOut"];
/** What there is to pick from with an account of one's own. */
export type Offer = Schemas["OfferOut"];
export type OfferedModel = Schemas["OfferedModelOut"];
/** Which emails someone gets, and when. */
export type EmailSettings = Schemas["EmailSettingsOut"];
export type EmailSettingsInput = Schemas["EmailSettingsIn"];
/** All that the link in an email can change. */
export type EmailSwitches = Schemas["EmailSwitches"];
export type Ratings = Schemas["RatingsOut"];
export type RatingReport = Schemas["RatingReportOut"];
/** Where someone is with a job, for wherever the job is shown. */
export type ApplicationRef = Schemas["ApplicationRefOut"];
export type Application = Schemas["ApplicationOut"];
export type ApplicationList = Schemas["ApplicationListOut"];
export type ApplicationDetail = Schemas["ApplicationDetailOut"];
export type ApplicationEvent = Schemas["EventOut"];
export type ApplicationInput = Schemas["ApplicationIn"];
export type NextStep = Schemas["NextStep"];
/** A talk with an employer: when, where and with whom. */
export type Interview = Schemas["InterviewOut"];
export type InterviewInput = Schemas["InterviewIn"];
/** What we found in an invitation that someone pasted. */
export type Invitation = Schemas["InvitationOut"];
export type Moment = Schemas["MomentOut"];
/** Likely questions, what helps with each, and what to have at hand on the day. */
export type Preparation = Schemas["PreparationOut"];
export type InterviewQuestion = Schemas["InterviewQuestionOut"];
export type InterviewQuestionInput = Schemas["InterviewQuestionIn"];
export type InterviewQuestionChange = Schemas["InterviewQuestionChange"];
/** Something for an answer: a line of the profile, or what only the person knows. */
export type Help = Schemas["HelpOut"];
/** An answer that someone has practised, and what to make of it. */
export type Try = Schemas["TryOut"];
export type TryInput = Schemas["TryIn"];
export type Remark = Schemas["RemarkOut"];
/** Something on the board that slips, and what it's about. */
export type Nudge = Schemas["NudgeOut"];
/** How far the letter for an application is. */
export type LetterStanding = Schemas["LetterStandingOut"];
/** A letter, or an answer to a question in a form, with what the checks found in it. */
export type WrittenText = Schemas["TextOut"];
export type WrittenTexts = Schemas["TextsOut"];
export type CheckedSentence = Schemas["CheckedSentenceOut"];
export type WritingStep = Schemas["WritingStepOut"];
export type SourceLine = Schemas["SourceLineOut"];
export type LetterInput = Schemas["LetterIn"];
/** How a letter sounds: one of five tones, or the person's own way. */
export type VoiceName = WrittenTexts["usual_tone"];
/** What a letter begins with. */
export type Opening = NonNullable<WrittenText["opens"]>;
/** How someone writes: their own texts, what we found in them, and what they chose. */
export type WritingPage = Schemas["WritingOut"];
export type WritingChoices = Schemas["WritingChoices"];
export type Tone = Schemas["ToneOut"];
export type WritingSample = Schemas["SampleOut"];
export type Manner = Schemas["MannerOut"];
export type QuestionInput = Schemas["QuestionIn"];
export type SentenceDecision = Schemas["DecisionIn"]["decision"];
/** The CV for one job, with every change in its place. */
export type CvForJob = Schemas["CvOut"];
export type CvDocument = Schemas["CvDocumentOut"];
export type CvEntry = Schemas["CvEntryOut"];
export type CvText = Schemas["CvTextOut"];
export type CvChange = Schemas["CvChangeOut"];
export type CvWording = Schemas["CvWordingIn"];
/** How far the CV for an application is. */
export type CvStanding = Schemas["CvStandingOut"];
/** How someone's CV and letters look, and what there is to choose from. */
export type DesignPage = Schemas["DesignOut"];
/** What they chose. Everything they left alone is null, and comes from the style. */
export type DesignChoices = Schemas["Choices"];
export type Design = Schemas["Design"];
export type CvPart = DesignPage["parts"][number];
/** A job, a project or a section of their own, which can be on their CV or not. */
export type Shorter = components["schemas"]["ShorterOut"];
export type CvPiece = DesignPage["pieces"][number];
/** A signature, as shapes of ink. */
export type Ink = Schemas["Ink"];
export type DesignPreview = Schemas["PreviewOut"];
export type DesignPreviewInput = Schemas["PreviewIn"];
/** What software gets out of the PDF, and the same document as plain text. */
export type DesignReading = Schemas["ReadingOut"];
export type Notices = Schemas["NoticesOut"];
export type Notice = Schemas["NoticeOut"];
export type DesignReadingInput = Schemas["ReadingIn"];
/** What the jobs within reach ask for, and how far applications got. */
export type Market = Schemas["MarketOut"];
export type Progress = Schemas["ProgressOut"];
/** What the Agent page starts with: earlier chats, goals to begin with, and how many are left. */
export type AgentStart = Schemas["AgentOut"];
export type ChatRef = Schemas["ChatRefOut"];
/** A goal and the questions that followed it. Each of them is a run. */
export type Chat = Schemas["ChatOut"];
export type Run = Schemas["RunOut"];
export type RunStep = Schemas["StepOut"];
export type Proposal = Schemas["ProposalOut"];
export type NotedJob = Schemas["NotedJobOut"];
export type GoalInput = Schemas["GoalIn"];
export type ReplyInput = Schemas["ReplyIn"];
/** What the list of jobs can be asked for. */
export type JobQuery = NonNullable<paths["/jobs"]["get"]["parameters"]["query"]>;

async function accessToken(): Promise<string | undefined> {
  const visitor = demoToken();
  if (visitor) return visitor;
  // getSession refreshes the access token first if it has expired.
  const { data } = await getSupabase().auth.getSession();
  return data.session?.access_token;
}

const withAccessToken: Middleware = {
  async onRequest({ request }) {
    const token = await accessToken();
    if (token) request.headers.set("Authorization", `Bearer ${token}`);
    return request;
  },
};

let client: ReturnType<typeof createClient<paths>> | undefined;

/** Typed client for the Landswell API. Types come from web/openapi.json. */
export function getApi() {
  if (!client) {
    client = createClient<paths>({ baseUrl: publicEnv().apiUrl });
    client.use(withAccessToken);
  }
  return client;
}
