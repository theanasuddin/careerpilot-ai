"use client";

import * as Dialog from "@radix-ui/react-dialog";
import { Command } from "cmdk";
import {
  Bookmark,
  Bot,
  Building2,
  Check,
  Cpu,
  Eye,
  FileUp,
  Languages,
  ListChecks,
  LoaderCircle,
  LogOut,
  Mail,
  MessageSquareText,
  PaletteIcon,
  PenLine,
  Plus,
  Scale,
  Search,
  SlidersHorizontal,
  Target,
  ThumbsUp,
} from "lucide-react";
import { useRouter } from "next/navigation";
import { useState, type ReactNode } from "react";

import { useInDemo } from "@/components/demo/use-in-demo";
import { useMessageDialog } from "@/components/messages/message-context";
import { ThemeIcon } from "@/components/theme/theme-icon";
import { useThemePreference } from "@/components/theme/use-theme-preference";
import { Kbd } from "@/components/ui/kbd";
import { Problem } from "@/components/ui/problem";
import { addJobHref, isAddress, siteOf } from "@/lib/adding";
import { useAskAgent } from "@/lib/api/agent";
import { useSearches } from "@/lib/api/searches";
import { leaveDemo, signOut } from "@/lib/auth";
import { filtersToSearch, LONGEST_SEARCH, NO_FILTERS } from "@/lib/jobs";
import { searchHref } from "@/lib/searches";
import { THEME_OPTIONS } from "@/lib/theme";

import { MAIN_NAV, SETTINGS_NAV } from "./nav-items";
import { usePalette } from "./palette-context";

const groupClasses =
  "px-1 py-1 [&_[cmdk-group-heading]]:px-2 [&_[cmdk-group-heading]]:pb-1 [&_[cmdk-group-heading]]:pt-2 [&_[cmdk-group-heading]]:text-xs [&_[cmdk-group-heading]]:font-medium [&_[cmdk-group-heading]]:text-fg-muted";

function Item({
  value,
  keywords,
  always,
  onSelect,
  children,
}: {
  value: string;
  keywords?: string[];
  /** Stays on the list whatever someone types. */
  always?: boolean;
  onSelect: () => void;
  children: ReactNode;
}) {
  return (
    <Command.Item
      value={value}
      keywords={keywords}
      forceMount={always}
      onSelect={onSelect}
      className="flex cursor-pointer select-none items-center gap-3 rounded-md px-2 py-2 text-sm text-fg data-[selected=true]:bg-accent-fill data-[selected=true]:text-white [&_svg]:size-4 [&_svg]:shrink-0"
    >
      {children}
    </Command.Item>
  );
}

/** From this many words on, someone is more likely to talk to the agent than to search. */
const A_SENTENCE = 4;

/** Takes what someone typed to the Jobs page or to the agent, and the address of an ad to where it
 * can be added. Listed below the pages and actions that match. */
function WithTheirWords({ words, close }: { words: string; close: () => void }) {
  const router = useRouter();
  const ask = useAskAgent();
  // There it only plays back what it did before.
  const inDemo = useInDemo();
  const count = words.split(/\s+/).length;

  if (isAddress(words)) {
    return (
      <Command.Group heading="With this link" forceMount className={groupClasses}>
        <Item
          value="Add the job at this address"
          always
          onSelect={() => {
            close();
            router.push(addJobHref({ link: words }));
          }}
        >
          <Plus aria-hidden="true" />
          <span className="truncate">Add the job on {siteOf(words)}</span>
        </Item>
      </Command.Group>
    );
  }

  const find = (
    <Item
      key="find"
      value="Find jobs with these words"
      always
      onSelect={() => {
        close();
        router.push(`/jobs${filtersToSearch({ ...NO_FILTERS, q: words.slice(0, LONGEST_SEARCH) })}`);
      }}
    >
      <Search aria-hidden="true" />
      <span className="truncate">Find jobs with &ldquo;{words}&rdquo;</span>
    </Item>
  );
  const agent = (
    <Item
      key="agent"
      value="Ask the agent these words"
      always
      onSelect={() => {
        if (ask.isPending) return;
        ask.mutate(
          { goal: words },
          {
            onSuccess: (run) => {
              close();
              router.push(`/agent/${run.chat_id}`);
            },
          },
        );
      }}
    >
      {ask.isPending ? <LoaderCircle className="animate-spin" aria-hidden="true" /> : <Bot aria-hidden="true" />}
      <span className="truncate">Ask the agent &ldquo;{words}&rdquo;</span>
    </Item>
  );

  return (
    <Command.Group heading="With your words" forceMount className={groupClasses}>
      {count > 1 && !inDemo ? (count >= A_SENTENCE ? [agent, find] : [find, agent]) : find}
      {ask.error ? (
        <div className="px-2 pb-2">
          <Problem error={ask.error} />
        </div>
      ) : null}
    </Command.Group>
  );
}

export function CommandPalette() {
  const { open, setOpen } = usePalette();
  return (
    <Dialog.Root open={open} onOpenChange={setOpen}>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-50 animate-fade bg-black/40 backdrop-blur-[2px]" />
        <Dialog.Content
          aria-describedby={undefined}
          className="fixed left-1/2 top-[12vh] z-50 w-[calc(100%-2rem)] max-w-xl -translate-x-1/2 animate-pop overflow-hidden rounded-xl bg-fill shadow-2xl ring-1 ring-line"
        >
          <Dialog.Title className="sr-only">Search pages and actions</Dialog.Title>
          <Palette close={() => setOpen(false)} />
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}

function Palette({ close }: { close: () => void }) {
  const router = useRouter();
  const [theme, setTheme] = useThemePreference();
  const inDemo = useInDemo();
  const { setOpen: setMessageOpen } = useMessageDialog();
  const { data: kept } = useSearches();
  const [typed, setTyped] = useState("");
  const words = typed.trim();

  function run(action: () => void) {
    close();
    action();
  }

  return (
    <Command label="Search pages and actions" loop>
      <div className="flex items-center gap-3 border-b border-line px-4">
        <Search className="size-4 shrink-0 text-fg-muted" aria-hidden="true" />
        <Command.Input
          value={typed}
          onValueChange={setTyped}
          // Long enough for the address of an ad.
          maxLength={2000}
          placeholder="Go to a page, find jobs or ask the agent"
          className="h-12 w-full bg-transparent text-sm text-fg outline-none placeholder:text-fg-muted"
        />
        <Kbd>Esc</Kbd>
      </div>
      <Command.List className="relative max-h-[min(24rem,60vh)] overflow-y-auto p-1 [scrollbar-width:thin]">
        <Command.Group heading="Go to" className={groupClasses}>
          {[...MAIN_NAV, SETTINGS_NAV].map((item) => (
            <Item
              key={item.href}
              value={item.label}
              keywords={item.keywords}
              onSelect={() => run(() => router.push(item.href))}
            >
              <item.icon aria-hidden="true" />
              {item.label}
            </Item>
          ))}
        </Command.Group>

        {kept?.items.length ? (
          <Command.Group heading="Your searches" className={groupClasses}>
            {kept.items.map((search) => (
              <Item
                key={search.id}
                value={`Search ${search.name}`}
                keywords={["saved", "jobs"]}
                onSelect={() => run(() => router.push(searchHref(search)))}
              >
                <Bookmark aria-hidden="true" />
                <span className="truncate">{search.name}</span>
              </Item>
            ))}
          </Command.Group>
        ) : null}

        <Command.Group heading="Actions" className={groupClasses}>
          <Item
            value="See your strong matches"
            keywords={["best", "score", "fit", "top"]}
            onSelect={() => run(() => router.push("/jobs?fit=strong"))}
          >
            <Target aria-hidden="true" />
            See your strong matches
          </Item>
          <Item
            value="Add a job"
            keywords={["link", "ad", "paste", "import", "url", "own", "file", "screenshot", "new"]}
            onSelect={() => run(() => router.push(addJobHref()))}
          >
            <Plus aria-hidden="true" />
            Add a job
          </Item>
          <Item
            value="Upload a CV"
            keywords={["resume", "pdf", "word", "file"]}
            onSelect={() => run(() => router.push("/documents#upload"))}
          >
            <FileUp aria-hidden="true" />
            Upload a CV
          </Item>
          <Item
            value="Choose a design for your documents"
            keywords={["cv", "letter", "style", "template", "typeface", "font", "colour", "color", "latex", "layout"]}
            onSelect={() => run(() => router.push("/documents/design"))}
          >
            <PaletteIcon aria-hidden="true" />
            Choose a design for your documents
          </Item>
          <Item
            value="Say how you write"
            keywords={["tone", "voice", "style", "letter", "sample", "own", "formal", "warm", "words", "spelling", "british"]}
            onSelect={() => run(() => router.push("/documents/writing"))}
          >
            <PenLine aria-hidden="true" />
            Say how you write
          </Item>
          <Item
            value="See what people notice in your CV"
            keywords={["resume", "check", "advice", "recruiter", "missing", "gaps", "phone"]}
            onSelect={() => run(() => router.push("/profile#noticed"))}
          >
            <Eye aria-hidden="true" />
            See what people notice in your CV
          </Item>
          <Item
            value="Edit your skills"
            keywords={["technologies", "tools"]}
            onSelect={() => run(() => router.push("/profile#skills"))}
          >
            <ListChecks aria-hidden="true" />
            Edit your skills
          </Item>
          <Item
            value="See jobs that don't ask for Finnish"
            keywords={["english", "language"]}
            onSelect={() => run(() => router.push("/jobs?finnish=not_asked"))}
          >
            <Languages aria-hidden="true" />
            See jobs that don&apos;t ask for Finnish
          </Item>
          <Item
            value="Edit job preferences"
            keywords={["titles", "locations", "remote", "seniority"]}
            onSelect={() => run(() => router.push("/settings#preferences"))}
          >
            <SlidersHorizontal aria-hidden="true" />
            Edit job preferences
          </Item>
          <Item
            value="Change how scores are made"
            keywords={["weights", "limits", "scoring", "match"]}
            onSelect={() => run(() => router.push("/settings#scoring"))}
          >
            <Scale aria-hidden="true" />
            Change how scores are made
          </Item>
          <Item
            value="Choose your emails"
            keywords={["daily", "alerts", "notifications", "digest", "unsubscribe"]}
            onSelect={() => run(() => router.push("/settings#emails"))}
          >
            <Mail aria-hidden="true" />
            Choose your emails
          </Item>
          {inDemo ? null : (
            <Item
              value="Choose your models"
              keywords={["ai", "language model", "openrouter", "claude", "gpt", "stronger", "automatic", "qwen"]}
              onSelect={() => run(() => router.push("/settings#models"))}
            >
              <Cpu aria-hidden="true" />
              Choose your models
            </Item>
          )}
          {inDemo ? null : (
            <Item
              value="Add an employer"
              keywords={["company", "companies", "watchlist", "board", "career site"]}
              onSelect={() => run(() => router.push("/settings#employers"))}
            >
              <Building2 aria-hidden="true" />
              Add an employer
            </Item>
          )}
          {inDemo ? null : (
            <Item
              value="Rate 40 jobs"
              keywords={["check", "scores", "evaluate", "measure"]}
              onSelect={() => run(() => router.push("/jobs/rate"))}
            >
              <ThumbsUp aria-hidden="true" />
              Rate 40 jobs
            </Item>
          )}
          {inDemo ? null : (
            <Item
              value="Send feedback"
              keywords={["bug", "problem", "broken", "wrong", "idea", "report", "help", "contact", "support"]}
              onSelect={() => run(() => setMessageOpen(true))}
            >
              <MessageSquareText aria-hidden="true" />
              Send feedback
            </Item>
          )}
        </Command.Group>

        <Command.Group heading="Theme" className={groupClasses}>
          {THEME_OPTIONS.map((option) => (
            <Item
              key={option.value}
              value={`${option.label} theme`}
              keywords={["appearance", "mode", "colour", "color"]}
              onSelect={() => run(() => setTheme(option.value))}
            >
              <ThemeIcon preference={option.value} />
              <span className="flex-1">Use {option.label.toLowerCase()} theme</span>
              {theme === option.value ? <Check aria-label="Current theme" /> : null}
            </Item>
          ))}
        </Command.Group>

        <Command.Group heading="Account" className={groupClasses}>
          <Item
            value={inDemo ? "Leave the demo" : "Sign out"}
            keywords={["log out", "logout", "exit"]}
            onSelect={() => run(() => void (inDemo ? leaveDemo() : signOut()))}
          >
            <LogOut aria-hidden="true" />
            {inDemo ? "Leave the demo" : "Sign out"}
          </Item>
        </Command.Group>

        {words ? <WithTheirWords words={words} close={close} /> : null}
      </Command.List>
      <div className="flex items-center gap-4 border-t border-line px-4 py-2 text-xs text-fg-muted">
        <span className="inline-flex items-center gap-1.5">
          <Kbd>↑</Kbd>
          <Kbd>↓</Kbd> to move
        </span>
        <span className="inline-flex items-center gap-1.5">
          <Kbd>Enter</Kbd> to open
        </span>
      </div>
    </Command>
  );
}
