import { useState } from "react";
import { motion } from "framer-motion";
import { Calculator, TrendingUp, DollarSign } from "lucide-react";
import { formatCurrency, apiFetch } from "@/lib/utils";

interface CalculationResult {
  inputs: Record<string, number>;
  monthly: Record<string, number | null>;
  returns: Record<string, number | null>;
}

export default function InvestmentCalculator() {
  const [purchasePrice, setPurchasePrice] = useState(2000000);
  const [monthlyRent, setMonthlyRent] = useState(12000);
  const [annualAppreciation, setAnnualAppreciation] = useState(6);
  const [holdingPeriod, setHoldingPeriod] = useState(5);
  const [deposit, setDeposit] = useState(10);
  const [interestRate, setInterestRate] = useState(11.5);
  const [result, setResult] = useState<CalculationResult | null>(null);

  const calculate = async () => {
    const params = new URLSearchParams({
      purchase_price: String(purchasePrice),
      monthly_rent: String(monthlyRent),
      annual_appreciation: String(annualAppreciation / 100),
      holding_period_years: String(holdingPeriod),
      deposit_percentage: String(deposit / 100),
      interest_rate: String(interestRate / 100),
    });
    const data = await apiFetch<CalculationResult>(`/investment/calculator?${params}`);
    setResult(data);
  };

  return (
    <div className="space-y-6 animate-fade-in">
      <div>
        <h1 className="text-2xl font-bold text-white">Investment Calculator</h1>
        <p className="text-surface-400 text-sm mt-1">
          Analyze potential returns on South African property investments
        </p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <motion.div
          initial={{ opacity: 0, x: -20 }}
          animate={{ opacity: 1, x: 0 }}
          className="glass-panel p-6 space-y-4"
        >
          <h2 className="text-lg font-semibold text-white flex items-center gap-2">
            <Calculator className="w-4 h-4 text-brand-400" />
            Property Details
          </h2>

          {[
            { label: "Purchase Price (ZAR)", value: purchasePrice, set: setPurchasePrice, min: 100000, max: 50000000, step: 50000 },
            { label: "Monthly Rent (ZAR)", value: monthlyRent, set: setMonthlyRent, min: 0, max: 200000, step: 500 },
            { label: "Annual Appreciation (%)", value: annualAppreciation, set: setAnnualAppreciation, min: 0, max: 30, step: 0.5 },
            { label: "Holding Period (years)", value: holdingPeriod, set: setHoldingPeriod, min: 1, max: 30, step: 1 },
            { label: "Deposit (%)", value: deposit, set: setDeposit, min: 5, max: 50, step: 1 },
            { label: "Interest Rate (%)", value: interestRate, set: setInterestRate, min: 5, max: 25, step: 0.25 },
          ].map((field) => (
            <div key={field.label}>
              <label className="text-sm text-surface-300 mb-1 block">{field.label}</label>
              <div className="flex items-center gap-3">
                <input
                  type="range"
                  min={field.min}
                  max={field.max}
                  step={field.step}
                  value={field.value}
                  onChange={(e) => field.set(Number(e.target.value))}
                  className="flex-1 accent-brand-500"
                />
                <input
                  type="number"
                  value={field.value}
                  onChange={(e) => field.set(Number(e.target.value))}
                  className="w-24 input-field text-right font-mono text-sm"
                />
              </div>
            </div>
          ))}

          <button onClick={calculate} className="btn-primary w-full">
            Calculate Returns
          </button>
        </motion.div>

        {result && (
          <motion.div
            initial={{ opacity: 0, x: 20 }}
            animate={{ opacity: 1, x: 0 }}
            className="space-y-4"
          >
            <div className="glass-panel p-6">
              <h2 className="text-lg font-semibold text-white mb-4 flex items-center gap-2">
                <TrendingUp className="w-4 h-4 text-emerald-400" />
                Returns Summary
              </h2>
              <div className="space-y-3">
                {[
                  { label: "Future Value", value: result.returns.future_value },
                  { label: "Net Profit", value: result.returns.net_profit },
                  { label: "ROI", value: result.returns.roi_percentage, suffix: "%" },
                  { label: "Gross Rental Yield", value: result.returns.gross_rental_yield, suffix: "%" },
                  { label: "Net Rental Yield", value: result.returns.net_rental_yield, suffix: "%" },
                ].map((item) => (
                  <div key={item.label} className="flex items-center justify-between py-2 border-b border-surface-700/50 last:border-0">
                    <span className="text-sm text-surface-300">{item.label}</span>
                    <span className="text-sm font-mono text-white">
                      {item.value != null
                        ? item.suffix
                          ? `${item.value.toFixed(2)}${item.suffix}`
                          : formatCurrency(item.value)
                        : "-"}
                    </span>
                  </div>
                ))}
              </div>
            </div>

            <div className="glass-panel p-6">
              <h2 className="text-lg font-semibold text-white mb-4 flex items-center gap-2">
                <DollarSign className="w-4 h-4 text-amber-400" />
                Monthly Breakdown
              </h2>
              <div className="space-y-3">
                {[
                  { label: "Bond Payment", value: result.monthly.bond_payment },
                  { label: "Total Monthly Cost", value: result.monthly.total_monthly_cost },
                  { label: "Monthly Rent", value: result.monthly.monthly_rent },
                  { label: "Monthly Cash Flow", value: result.monthly.monthly_cash_flow },
                ].map((item) => (
                  <div key={item.label} className="flex items-center justify-between py-2 border-b border-surface-700/50 last:border-0">
                    <span className="text-sm text-surface-300">{item.label}</span>
                    <span className={`text-sm font-mono ${item.value != null && item.value < 0 ? "text-red-400" : "text-white"}`}>
                      {item.value != null ? formatCurrency(item.value) : "-"}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          </motion.div>
        )}
      </div>
    </div>
  );
}
