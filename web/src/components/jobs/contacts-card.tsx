import { Mail, Phone } from "lucide-react";
import { useId } from "react";

import { Card, CardHeader } from "@/components/ui/card";
import type { Contact } from "@/lib/api/client";

const linkClasses =
  "inline-flex min-w-0 items-center gap-1.5 text-fg-muted underline-offset-4 hover:text-fg hover:underline [&_svg]:size-3.5 [&_svg]:shrink-0";

/** The people that an ad names for questions, or that someone wrote down for a job of their own. */
export function ContactsCard({ contacts, fromAd }: { contacts: Contact[]; fromAd: boolean }) {
  const id = useId();
  if (!contacts.length) return null;
  return (
    <Card aria-labelledby={id}>
      <CardHeader
        id={id}
        title="Who to ask"
        description={fromAd ? "The ad names them for questions about the job." : undefined}
      />
      <ul className="grid grid-cols-1 gap-x-10 gap-y-5 sm:grid-cols-2">
        {contacts.map(({ name, role, email, phone }, index) => (
          <li key={index} className="min-w-0 space-y-1.5 text-sm">
            {name || role ? (
              <p className="[overflow-wrap:anywhere]">
                {name ? <span className="font-medium text-fg">{name}</span> : null}
                {name && role ? <br /> : null}
                {role ? <span className="text-fg-muted">{role}</span> : null}
              </p>
            ) : null}
            {email ? (
              <p className="flex">
                <a href={`mailto:${email}`} className={linkClasses}>
                  <Mail aria-hidden="true" />
                  <span className="truncate">{email}</span>
                </a>
              </p>
            ) : null}
            {phone ? (
              <p className="flex">
                <a href={`tel:${phone.replace(/[^+\d]/g, "")}`} className={linkClasses}>
                  <Phone aria-hidden="true" />
                  {phone}
                </a>
              </p>
            ) : null}
          </li>
        ))}
      </ul>
    </Card>
  );
}
