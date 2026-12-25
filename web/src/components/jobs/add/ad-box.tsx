"use client";

import { FileUp, Link2, ScanText, X } from "lucide-react";
import {
  useId,
  useRef,
  useState,
  type ClipboardEvent,
  type DragEvent,
  type KeyboardEvent,
  type ReactNode,
  type Ref,
} from "react";

import { Button } from "@/components/ui/button";
import { inputClasses } from "@/components/ui/field";
import { AD_FILES, linkIn, siteOf, type Given } from "@/lib/adding";
import { cn } from "@/lib/cn";

// The API takes no more. Formatting is a help and nothing it can't do without.
const LONGEST_HTML = 1_500_000;

const plain = (text: string) => text.replace(/\s+/g, " ").trim();

/** What was copied, with the formatting that browsers copy along. It says which lines are headings
 * and which are bullets. */
type Copied = { text: string; html: string };

function copiedIn(data: DataTransfer): Copied {
  const html = data.getData("text/html");
  return { text: data.getData("text/plain"), html: html.length <= LONGEST_HTML ? html : "" };
}

/**
 * One box for everything a job can come from. It takes typing, pasting and dropping, and what's
 * pasted into the empty box is looked at right away.
 */
export function AdBox({
  ref,
  value,
  onChange,
  link,
  onForgetLink,
  onGive,
  working,
  children,
}: {
  ref?: Ref<HTMLTextAreaElement>;
  value: string;
  onChange: (value: string) => void;
  /** The address of the ad, when we couldn't open it and need its text. */
  link: string | null;
  onForgetLink: () => void;
  onGive: (given: Given) => void;
  /** The last thing is being looked at. */
  working: boolean;
  /** Beside the buttons. */
  children?: ReactNode;
}) {
  const id = useId();
  const file = useRef<HTMLInputElement>(null);
  const [over, setOver] = useState(false);
  const [copied, setCopied] = useState<Copied>({ text: "", html: "" });

  function giveText({ text, html }: Copied) {
    onChange(text);
    onGive({ kind: "text", text, html });
  }

  function giveFiles(files: File[]) {
    if (files.length) onGive({ kind: "files", files });
  }

  function submit() {
    if (!value.trim() || working) return;
    // The formatting only counts as long as the box still holds what was pasted.
    onGive({ kind: "text", text: value, html: plain(copied.text) === plain(value) ? copied.html : null });
  }

  function onPaste(event: ClipboardEvent<HTMLTextAreaElement>) {
    const { clipboardData: data, currentTarget: box } = event;
    const paste = copiedIn(data);
    // A screenshot. Office copies a picture along with every text, so words go first.
    if (data.files.length && !paste.text.trim()) {
      event.preventDefault();
      giveFiles([...data.files]);
      return;
    }
    setCopied(paste);
    const all = box.selectionStart === 0 && box.selectionEnd === box.value.length;
    if (all && paste.text.trim()) {
      event.preventDefault();
      giveText(paste);
    }
  }

  function onKeyDown(event: KeyboardEvent) {
    const done = event.key === "Enter" && !event.nativeEvent.isComposing;
    // An address has only one line. In an ad, Enter begins the next one.
    if (done && (event.ctrlKey || event.metaKey || (!event.shiftKey && linkIn(value)))) {
      event.preventDefault();
      submit();
    }
  }

  function onDrop(event: DragEvent) {
    event.preventDefault();
    setOver(false);
    if (working) return;
    const data = event.dataTransfer;
    if (data.files.length) return giveFiles([...data.files]);
    // Dragged over from another window: a link, or a part of a page.
    const address = data.getData("text/uri-list").split(/[\r\n]+/).find((line) => line && !line.startsWith("#"));
    const paste = address ? { text: address, html: "" } : copiedIn(data);
    if (paste.text.trim()) giveText(paste);
  }

  return (
    <section
      aria-labelledby={`${id}-label`}
      onDragOver={(event) => {
        event.preventDefault();
        setOver(true);
      }}
      onDragLeave={(event) => {
        if (!event.currentTarget.contains(event.relatedTarget as Node | null)) setOver(false);
      }}
      onDrop={onDrop}
      className={cn(
        "space-y-4 rounded-xl border border-dashed p-4 transition-colors md:p-6",
        over ? "border-hue bg-hue/5" : "border-field bg-surface/50",
      )}
    >
      {link ? (
        <p className="flex min-w-0 items-center gap-2 text-sm text-fg-muted">
          <Link2 className="size-4 shrink-0" aria-hidden="true" />
          <a
            href={/^https?:/i.test(link) ? link : `https://${link}`}
            target="_blank"
            rel="noopener noreferrer"
            className="truncate text-fg underline-offset-4 hover:underline"
          >
            {link}
            <span className="sr-only"> (opens in a new tab)</span>
          </a>
          <button type="button" onClick={onForgetLink} className="shrink-0 rounded-md p-1 hover:text-fg">
            <X className="size-4" aria-hidden="true" />
            <span className="sr-only">Forget this link</span>
          </button>
        </p>
      ) : null}
      <div className="space-y-1.5">
        <label id={`${id}-label`} htmlFor={id} className="block text-sm font-medium text-fg">
          {link ? `The text of the ad on ${siteOf(link)}` : "A link, or the whole text of an ad"}
        </label>
        <textarea
          ref={ref}
          id={id}
          value={value}
          onChange={(event) => onChange(event.target.value)}
          onPaste={onPaste}
          onKeyDown={onKeyDown}
          disabled={working}
          spellCheck={false}
          autoComplete="off"
          placeholder={link ? "Copy all of it there and paste it here" : "Paste it here"}
          aria-describedby={`${id}-hint`}
          className={cn(inputClasses, "field-sizing-content max-h-[40dvh] min-h-28 resize-none leading-relaxed")}
        />
      </div>
      <div className="flex flex-wrap items-center gap-x-4 gap-y-3">
        <input
          ref={file}
          type="file"
          accept={AD_FILES}
          multiple
          className="sr-only"
          tabIndex={-1}
          aria-hidden="true"
          onChange={(event) => {
            giveFiles([...(event.target.files ?? [])]);
            event.target.value = "";
          }}
        />
        <Button onClick={submit} disabled={!value.trim() || working}>
          <ScanText aria-hidden="true" />
          Read the ad
        </Button>
        <Button variant="secondary" onClick={() => file.current?.click()} disabled={working}>
          <FileUp aria-hidden="true" />
          Choose a file
        </Button>
        {children}
        <p id={`${id}-hint`} className="min-w-0 flex-1 basis-60 text-xs leading-relaxed text-fg-muted">
          <span className="pointer-fine:hidden">A</span>
          <span className="hidden pointer-fine:inline">Or drop one here: a</span> PDF, a Word file, a saved page, or
          screenshots of the ad.
        </p>
      </div>
    </section>
  );
}
