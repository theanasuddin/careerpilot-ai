import Link from "next/link";

import { Card, CardHeader } from "@/components/ui/card";
import type { Market } from "@/lib/api/client";
import { filtersToSearch, NO_FILTERS } from "@/lib/jobs";

const numbers = "w-20 py-2.5 text-right tabular-nums";

/** The employers with the most jobs that fit. */
export function EmployersCard({ employers }: { employers: Market["employers"] }) {
  return (
    <Card aria-labelledby="employers-title">
      <CardHeader
        id="employers-title"
        title="Who has the most for you"
        description={employers.length ? undefined : "No employer has a strong or possible match right now."}
        alone={!employers.length}
      />
      {employers.length ? (
        <table className="-my-1 w-full text-sm">
          <thead>
            <tr className="border-b border-line text-xs text-fg-muted">
              <th scope="col" className="pb-2 text-left font-normal">
                Employer
              </th>
              <th scope="col" className="pb-2 text-right font-normal">
                Strong
              </th>
              <th scope="col" className="pb-2 text-right font-normal">
                Possible
              </th>
            </tr>
          </thead>
          <tbody className="divide-y divide-line">
            {employers.map(({ name, slug, strong, possible }) => (
              <tr key={slug ?? name}>
                <th scope="row" className="py-2.5 text-left font-medium text-fg">
                  {slug ? (
                    <Link
                      href={`/jobs${filtersToSearch({ ...NO_FILTERS, company: [slug], fit: ["strong", "possible"] })}`}
                      className="hover:text-accent-text"
                    >
                      {name}
                    </Link>
                  ) : (
                    name
                  )}
                </th>
                <td className={`${numbers} ${strong ? "font-medium text-fg" : "text-fg-muted"}`}>{strong}</td>
                <td className={`${numbers} text-fg-muted`}>{possible}</td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : null}
    </Card>
  );
}
