/** Where everything the API said is kept, for the queries and for whatever changes them. */

export const meKey = ["me"] as const;
export const profileKey = ["profile"] as const;
export const replacementsKey = ["profile-replacements"] as const;
export const documentsKey = ["documents"] as const;
export const documentKey = (id: string) => ["document", id] as const;
/** Everything that lists jobs: the Jobs page, its filters and the best matches on Today. */
export const jobsKey = ["jobs"] as const;
export const jobListKey = [...jobsKey, "list"] as const;
export const jobFiltersKey = [...jobsKey, "filters"] as const;
export const bestMatchesKey = [...jobsKey, "best"] as const;
/** The pages of single jobs. */
export const jobPagesKey = ["job"] as const;
export const jobKey = (id: number) => [...jobPagesKey, id] as const;
/** The board, and the pages of single applications. */
export const applicationsKey = ["applications"] as const;
export const applicationPagesKey = ["application"] as const;
export const applicationKey = (id: string) => [...applicationPagesKey, id] as const;
/** The letter of an application. */
export const textsKey = (applicationId: string) => ["texts", applicationId] as const;
export const ratingsKey = ["ratings"] as const;
export const ratingReportKey = ["rating-report"] as const;
/** What the Agent page starts with. */
export const agentKey = ["agent"] as const;
export const chatsKey = ["agent-chat"] as const;
export const chatKey = (id: string) => [...chatsKey, id] as const;
