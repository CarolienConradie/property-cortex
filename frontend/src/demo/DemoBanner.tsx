import { Database } from "lucide-react";

/**
 * The permanent demo banner.
 *
 * Not dismissible, and deliberately not a toast. A reviewer arriving from a
 * portfolio link has no way of knowing whether the numbers in front of them are
 * a real customer's, so the page has to say so for as long as they are on it —
 * a notice that can be closed is a notice that will be, two seconds before the
 * screenshot.
 */
export default function DemoBanner() {
  return (
    <div
      role="note"
      aria-label="Demonstration notice"
      className="shrink-0 border-b border-amber-500/30 bg-amber-500/10 px-4 py-2 text-amber-200 md:px-6"
    >
      <div className="flex items-start gap-2.5 text-xs leading-relaxed">
        <Database className="mt-0.5 h-3.5 w-3.5 shrink-0 text-amber-400" aria-hidden="true" />
        <p>
          <span className="font-semibold text-amber-100">Public demo.</span> Read-only: there is no
          backend to write to, and nothing you do here is saved. The map and property pages hold a
          committed extract of open HM Land Registry data for three districts — no real customer
          data, and no account can be created or reached from here. The evaluation figures beside
          them are the full published run; the two scales are labelled separately.
        </p>
      </div>
    </div>
  );
}
