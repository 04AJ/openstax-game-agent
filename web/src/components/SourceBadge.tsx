import type { EventSource } from "../types";

const SOURCES: Record<EventSource, { label: string; title: string }> = {
  scripted: { label: "📜 Scripted", title: "Templated explanation built from the textbook's facts and calculators." },
};

/** Where a rival's explanation came from, as a small badge beside it. */
export function SourceBadge({ source }: { source?: EventSource }) {
  const known = source ? SOURCES[source] : undefined;
  if (!known) return null;
  return (
    <span className={`source-badge ${source}`} title={known.title}>
      {known.label}
    </span>
  );
}
