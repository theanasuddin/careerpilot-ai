import { queryOptions, useMutation, useQuery, useQueryClient, type QueryClient } from "@tanstack/react-query";

import { isPicture } from "@/lib/adding";
import { isLarge } from "@/lib/attachments";
import { KIND_OF, pickedIn, toggled } from "@/lib/packs";
import { asPages } from "@/lib/pictures";
import { getSupabase } from "@/lib/supabase/client";

import {
  getApi,
  type AttachmentDetail,
  type AttachmentInput,
  type FactsInput,
  type PackInput,
  type Spot,
  type Wanted,
} from "./client";
import { ApiError, call } from "./errors";
import { download } from "./files";
import { attachmentKey, attachmentPageKey, attachmentsKey, packKey, packsKey } from "./keys";
import { profileChanged } from "./queries";
import { profileNow, type ProfileChange } from "./undo";

const pathOf = (id: string) => ({ path: { attachment_id: id } });

/** Certificates, diplomas, references and work samples, in the order they'd go out. */
export function useAttachments() {
  return useQuery({
    queryKey: attachmentsKey,
    queryFn: () => call(getApi().GET("/attachments")),
  });
}

export function useAttachment(id: string) {
  return useQuery({
    queryKey: attachmentKey(id),
    queryFn: () => call(getApi().GET("/attachments/{attachment_id}", { params: pathOf(id) })),
  });
}

const asDataUrl = (blob: Blob) =>
  new Promise<string>((done, failed) => {
    const reader = new FileReader();
    reader.onload = () => done(reader.result as string);
    reader.onerror = () => failed(reader.error);
    reader.readAsDataURL(blob);
  });

/** One page as a picture, counted from 0. It comes without its black bars, so that they can move. */
export function useAttachmentPage(id: string, page: number, wanted = true) {
  return useQuery({
    queryKey: attachmentPageKey(id, page),
    queryFn: async () => {
      const picture = await call(
        getApi().GET("/attachments/{attachment_id}/pages/{number}", {
          params: { path: { attachment_id: id, number: page + 1 }, query: { bare: true } },
          parseAs: "blob",
        }),
      );
      return asDataUrl(picture as unknown as Blob);
    },
    enabled: wanted,
    staleTime: Infinity,
  });
}

// Adding

const FOLDER = "cvs";
const NOT_STORED = "We couldn't store this file. Check your connection and try again.";

/** More than fits through the API goes into the person's own folder first. Nobody else can read or
 * write there. The API takes it from there, and makes a heavy scan lighter. */
async function sendLarge(file: File) {
  const { auth, storage } = getSupabase();
  const { data } = await auth.getSession();
  if (!data.session) throw new ApiError(0, "storage_unavailable", NOT_STORED);
  const name = `in-${crypto.randomUUID()}.pdf`;
  const path = `${data.session.user.id}/${name}`;
  const { error } = await storage.from(FOLDER).upload(path, file, { contentType: "application/pdf" });
  if (error) throw new ApiError(0, "storage_unavailable", NOT_STORED);
  try {
    return await call(getApi().POST("/attachments/arrived", { body: { name, file_name: file.name } }));
  } catch (problem) {
    // Whether the API got as far as clearing up, nobody can tell from here.
    await storage.from(FOLDER).remove([path]);
    throw problem;
  }
}

/** One document: a PDF, or photos of its pages in their order. */
async function send(files: File[]) {
  const [first] = files;
  const arePhotos = files.every(isPicture);
  if (!arePhotos && isLarge(first)) return sendLarge(first);
  const parts = arePhotos ? await asPages(files) : files;
  return call(
    getApi().POST("/attachments", {
      // The generated type calls a file a string.
      body: { files: parts as unknown as string[], file_name: first.name },
      bodySerializer: () => {
        const form = new FormData();
        for (const part of parts) form.append("files", part);
        form.append("file_name", first.name);
        return form;
      },
    }),
  );
}

/** The list, and what goes out with each application. */
function listChanged(queryClient: QueryClient) {
  void queryClient.invalidateQueries({ queryKey: attachmentsKey, exact: true });
  void queryClient.invalidateQueries({ queryKey: packsKey });
}

function attachmentChanged(queryClient: QueryClient, attachment: AttachmentDetail) {
  queryClient.setQueryData(attachmentKey(attachment.id), attachment);
  listChanged(queryClient);
}

export function useAddAttachment() {
  const queryClient = useQueryClient();
  return useMutation({
    // One after the other, so that no two get the same name.
    scope: { id: "attachments" },
    mutationFn: send,
    onSuccess: (attachment) => attachmentChanged(queryClient, attachment),
  });
}

// One of them

/** Whatever someone says about it comes back as a whole. */
function useChanging<Said>(id: string, change: (said: Said) => Promise<AttachmentDetail>) {
  const queryClient = useQueryClient();
  return useMutation({
    scope: { id: `attachment-${id}` },
    mutationFn: change,
    onSuccess: (attachment) => attachmentChanged(queryClient, attachment),
  });
}

const sayWhatItIs = (id: string, body: AttachmentInput) =>
  call(getApi().PUT("/attachments/{attachment_id}", { params: pathOf(id), body }));

/** Put right what we made of it, or say that it's right. */
export function useSayWhatItIs(id: string) {
  return useChanging(id, (body: AttachmentInput) => sayWhatItIs(id, body));
}

/** Black bars over what nobody needs to see. These are all of them. */
export function useCoverPlaces(id: string) {
  return useChanging(id, (bars: Spot[]) =>
    call(getApi().PUT("/attachments/{attachment_id}/bars", { params: pathOf(id), body: { bars } })),
  );
}

type Settled = { attachment: AttachmentDetail; change: ProfileChange | null };

/** Put some of what it says on the profile, or say that it doesn't belong there. What changed on the
 * profile comes along, so that it can be taken back. */
export function useSettleFacts(id: string) {
  const queryClient = useQueryClient();
  return useMutation({
    scope: { id: `attachment-${id}` },
    mutationFn: async (body: FactsInput): Promise<Settled> => {
      const before = body.take?.length ? await profileNow() : null;
      const attachment = await call(
        getApi().POST("/attachments/{attachment_id}/facts", {
          params: pathOf(id),
          body: { take: [], drop: [], bring_back: [], ...body },
        }),
      );
      return { attachment, change: before && { before, after: await profileNow() } };
    },
    onSuccess: ({ attachment, change }) => {
      if (change) profileChanged(queryClient, change.after);
      attachmentChanged(queryClient, attachment);
    },
    // The profile says something else by now, and so do the offers.
    onError: () => void queryClient.invalidateQueries({ queryKey: attachmentKey(id) }),
  });
}

/** The PDF under its proper name, with its bars. */
export function useDownloadAttachment(id: string) {
  return useMutation({
    mutationFn: () =>
      download(getApi().GET("/attachments/{attachment_id}/file", { params: pathOf(id), parseAs: "blob" })),
  });
}

export function useDeleteAttachment() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => call(getApi().DELETE("/attachments/{attachment_id}", { params: pathOf(id) })),
    onSuccess: (_, id) => {
      // Its page may be open for another moment, and asking for it again would show an error.
      void queryClient.invalidateQueries({ queryKey: attachmentKey(id), refetchType: "none" });
      listChanged(queryClient);
    },
  });
}

// What goes out with an application

const applicationOf = (id: string) => ({ path: { application_id: id } });

const packOf = (applicationId: string) =>
  queryOptions({
    queryKey: packKey(applicationId),
    queryFn: () => call(getApi().GET("/applications/{application_id}/pack", { params: applicationOf(applicationId) })),
  });

export function usePack(applicationId: string) {
  return useQuery(packOf(applicationId));
}

const choose = (applicationId: string, body: PackInput) =>
  call(getApi().PUT("/applications/{application_id}/pack", { params: applicationOf(applicationId), body }));

/** One change after the other, and a download only once they're through. */
const inTurn = (applicationId: string) => ({ id: `pack-${applicationId}` });

/** Pick the parts, or go back to what we'd send. */
export function useChoosePack(applicationId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    scope: inTurn(applicationId),
    mutationFn: (parts: PackInput | null) =>
      parts
        ? choose(applicationId, parts)
        : call(getApi().DELETE("/applications/{application_id}/pack", { params: applicationOf(applicationId) })),
    onSuccess: (pack) => queryClient.setQueryData(packKey(applicationId), pack),
    onError: () => void queryClient.invalidateQueries({ queryKey: packKey(applicationId) }),
  });
}

/** What someone adds right there goes along, whatever we'd make of it. When the ad asks for it and
 * we can't tell what it is, as with a scan, it's what they were asked for. */
export function usePutInPack(applicationId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    scope: inTurn(applicationId),
    mutationFn: async ({ added, wanted }: { added: AttachmentDetail[]; wanted?: Wanted }) => {
      const kind = wanted && KIND_OF[wanted];
      const papers: AttachmentDetail[] = [];
      for (const paper of added) {
        const { id, title, issuer, issued_on } = paper;
        const unknown = paper.kind === "other" && !paper.checked;
        papers.push(kind && unknown ? await sayWhatItIs(id, { kind, title, issuer, issued_on }) : paper);
      }
      const pack = await queryClient.fetchQuery({ ...packOf(applicationId), staleTime: 0 });
      const picked = pickedIn(pack);
      const all = papers.reduce((sofar, { id }) => toggled(sofar, id, true), picked);
      if (all.attachments.length > picked.attachments.length) await choose(applicationId, all);
      return papers;
    },
    onSuccess: (papers) => {
      for (const paper of papers) queryClient.setQueryData(attachmentKey(paper.id), paper);
      listChanged(queryClient);
    },
  });
}

type Taken = {
  /** All of it as one PDF, or each part as a file of its own. */
  format: "pdf" | "zip";
  /** The key of a part that they want by itself. */
  only?: string;
};

export function useDownloadPack(applicationId: string) {
  return useMutation({
    scope: inTurn(applicationId),
    mutationFn: ({ format, only }: Taken) =>
      download(
        getApi().GET("/applications/{application_id}/pack/{format}", {
          params: { path: { application_id: applicationId, format }, query: { only } },
          parseAs: "blob",
        }),
      ),
  });
}
