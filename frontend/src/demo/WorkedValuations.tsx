import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { Scale } from "lucide-react";
import { formatMoney } from "@/stores/useCountryStore";
import { loadValuations, type WorkedValuation } from "./adapter";

/**
 * The demo's worked valuations, against the prices actually paid.
 *
 * The demo precomputes a dozen of these because the serving model cannot run in
 * a browser. Listing them here is not decoration: without it the only way to
 * reach one is to guess which of 22,824 map points happens to be among the
 * twelve, and every other click answers "no precomputed valuation", which reads
 * as a broken page rather than as the honest limit it is.
 *
 * The recorded price is shown beside every estimate, so the model can be seen
 * being wrong where it is wrong. One of the twelve falls outside its own 80%
 * interval, which is roughly what a calibrated 80% interval should do.
 */
export default function WorkedValuations() {
  const { data, isLoading } = useQuery({
    queryKey: ["demo", "worked-valuations"],
    queryFn: loadValuations,
    staleTime: Infinity,
  });

  if (isLoading || !data?.length) return null;

  const covered = data.filter(inInterval).length;

  return (
    <section className="glass-panel p-5">
      <div className="mb-1 flex items-center gap-2">
        <Scale className="h-4 w-4 text-brand-400" aria-hidden="true" />
        <h2 className="text-sm font-semibold text-surface-100">
          Worked valuations, against the price actually paid
        </h2>
      </div>
      <p className="mb-4 text-xs leading-relaxed text-surface-400">
        {data.length} real sales, valued by the fitted model with its calibrated 80% interval.{" "}
        <span className="text-surface-300">
          {covered} of {data.length} intervals contain the recorded price.
        </span>{" "}
        All three districts are inside the sixteen the model trained on, so these are the
        0.679 case — a town it has never seen scores 0.175.
      </p>
      <div className="overflow-x-auto">
        <table className="w-full text-xs">
          <thead>
            <tr className="border-b border-surface-700/50 text-surface-400">
              <th className="px-2 py-2 text-left font-medium">District</th>
              <th className="px-2 py-2 text-left font-medium">Sold</th>
              <th className="px-2 py-2 text-right font-medium">Paid</th>
              <th className="px-2 py-2 text-right font-medium">Estimate</th>
              <th className="px-2 py-2 text-right font-medium">80% interval</th>
              <th className="px-2 py-2 text-right font-medium">Covers</th>
            </tr>
          </thead>
          <tbody>
            {data.map((valuation) => {
              const covers = inInterval(valuation);
              return (
                <tr
                  key={valuation.property_id}
                  className="border-b border-surface-800/60 last:border-0"
                >
                  <td className="px-2 py-2">
                    <Link
                      to={`/properties/${valuation.property_id}`}
                      className="capitalize text-brand-300 hover:text-brand-200 hover:underline"
                    >
                      {valuation.demo.district}
                    </Link>
                  </td>
                  <td className="px-2 py-2 font-mono text-surface-400">
                    {valuation.demo.sale_date.slice(0, 7)}
                  </td>
                  <td className="px-2 py-2 text-right font-mono text-surface-200">
                    {formatMoney(valuation.demo.recorded_price)}
                  </td>
                  <td className="px-2 py-2 text-right font-mono text-surface-200">
                    {formatMoney(valuation.predicted_value)}
                  </td>
                  <td className="px-2 py-2 text-right font-mono text-surface-500">
                    {formatMoney(valuation.interval.lower)} – {formatMoney(valuation.interval.upper)}
                  </td>
                  <td
                    className={`px-2 py-2 text-right font-medium ${
                      covers ? "text-emerald-400" : "text-amber-400"
                    }`}
                  >
                    {covers ? "yes" : "no"}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </section>
  );
}

function inInterval(valuation: WorkedValuation): boolean {
  const { lower, upper } = valuation.interval;
  const paid = valuation.demo.recorded_price;
  return paid >= lower && paid <= upper;
}
