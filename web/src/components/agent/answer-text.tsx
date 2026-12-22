import { answerBlocks } from "@/lib/agent";

/** The agent's words. It writes plain text, with a dash in front of the points of a list. */
export function AnswerText({ text }: { text: string }) {
  return (
    <div className="max-w-prose animate-fade space-y-3 leading-relaxed text-fg">
      {answerBlocks(text).map((block, index) =>
        typeof block === "string" ? (
          <p key={index}>{block}</p>
        ) : (
          <ul key={index} className="list-disc space-y-1.5 pl-5 marker:text-fg-muted">
            {block.map((point, place) => (
              <li key={place}>{point}</li>
            ))}
          </ul>
        ),
      )}
    </div>
  );
}
