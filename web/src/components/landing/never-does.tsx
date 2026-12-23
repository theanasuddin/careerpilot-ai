const PROMISES = [
  {
    title: "Send anything",
    body: "It never writes to an employer. Every application goes out from you.",
  },
  {
    title: "Make up a past for you",
    body: "What your CV doesn't say is left out of a letter or underlined, so you can't sign it by accident.",
  },
  {
    title: "Decide for you",
    body: "The same rules score every job, you can change what counts, and the agent waits for your yes.",
  },
];

export function NeverDoes() {
  return (
    <section aria-labelledby="never-does-title" className="border-t border-line py-16 md:py-20">
      <h2 id="never-does-title" className="text-3xl font-bold tracking-tight">
        What it won&apos;t do
      </h2>
      <ul className="mt-8 grid gap-8 md:grid-cols-3 md:gap-10">
        {PROMISES.map(({ title, body }) => (
          <li key={title} className="space-y-2 border-l border-hue/50 pl-5">
            <h3 className="font-semibold">{title}</h3>
            <p className="text-sm leading-relaxed text-fg-muted">{body}</p>
          </li>
        ))}
      </ul>
    </section>
  );
}
