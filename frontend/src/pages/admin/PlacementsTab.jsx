import { useState } from "react";
import { getInstitutionSummary } from "../../api/analytics.js";
import { useLoad } from "../../hooks/useLoad.js";
import { branchRateRows, formatRate, parseBatchYearInput, pluralise } from "../../utils/analytics.js";
import { cardCls, errorBoxCls, inputCls, labelCls, primarySmBtnCls, secondaryBtnCls, tdCls, thCls } from "../../components/styles.js";
import BarChart from "../../components/BarChart.jsx";
import EmptyState from "../../components/EmptyState.jsx";
import Spinner from "../../components/Spinner.jsx";
import StatCard from "../../components/StatCard.jsx";

export default function PlacementsTab() {
  const [input, setInput] = useState("");
  const [year, setYear] = useState(null); // the batch year actually applied; null = every batch
  const [inputError, setInputError] = useState("");
  const { data, error, loading, reload } = useLoad(() => getInstitutionSummary(year));

  function handleSubmit(event) {
    event.preventDefault();
    const parsed = parseBatchYearInput(input);
    if (!parsed.ok) {
      setInputError(parsed.error);
      return;
    }
    setInputError("");
    setYear(parsed.year);
    reload();
  }

  function handleClear() {
    setInput("");
    setInputError("");
    setYear(null);
    reload();
  }

  const totals = data ? data.totals : null;

  return (
    <div>
      <form onSubmit={handleSubmit} className="mb-6 flex flex-wrap items-end gap-3" noValidate>
        <div>
          <label htmlFor="batch-year" className={labelCls}>Batch year</label>
          <input
            id="batch-year"
            inputMode="numeric"
            className={inputCls + " w-40"}
            placeholder="All batches"
            value={input}
            onChange={(e) => setInput(e.target.value)}
          />
        </div>
        <button type="submit" className={primarySmBtnCls}>Show</button>
        <button type="button" className={secondaryBtnCls} onClick={handleClear}>All batches</button>
        {inputError && <p className="basis-full text-xs text-red-600" role="alert">{inputError}</p>}
      </form>

      {loading && !data ? (
        <Spinner />
      ) : error ? (
        <p className={errorBoxCls} role="alert">{error}</p>
      ) : (
        <div className="space-y-6">
          <p className="text-sm text-slate-500">
            {data.batch_year === null ? "All batches." : "Batch of " + data.batch_year + "."} Counts only active students;
            a student is placed when at least one application is selected.
          </p>

          <div className="grid grid-cols-2 gap-4 lg:grid-cols-5">
            <StatCard label="Students" value={totals.students} hint={pluralise(totals.with_application, "has applied", "have applied")} />
            <StatCard label="Placed" value={totals.placed} />
            <StatCard label="Placement rate" value={formatRate(totals.placement_rate)} hint="of students" />
            <StatCard label="Offers" value={totals.offers} hint="selected applications" />
            <StatCard label="Applications" value={totals.applications} />
          </div>

          <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
            <StatCard label="Verified companies" value={totals.companies_verified} />
            <StatCard label="Pending companies" value={totals.companies_pending} />
            <StatCard label="Open drives" value={totals.drives_open} />
            <StatCard label="All drives" value={totals.drives_total} />
          </div>

          <section className={cardCls + " p-5"} aria-labelledby="branch-heading">
            <h2 id="branch-heading" className="text-base font-semibold text-slate-900">Placement rate by branch</h2>
            {data.by_branch.length === 0 ? (
              <EmptyState title="No students match" hint="Try another batch year, or show all batches." />
            ) : (
              <>
                <div className="mt-4">
                  <BarChart rows={branchRateRows(data.by_branch)} max={100} ariaLabel="Placement rate by branch" />
                </div>
                <div className="mt-5 overflow-x-auto">
                  <table className="min-w-full text-left text-sm">
                    <thead className="bg-slate-50">
                      <tr>
                        <th className={thCls}>Branch</th>
                        <th className={thCls}>Students</th>
                        <th className={thCls}>Applied</th>
                        <th className={thCls}>Placed</th>
                        <th className={thCls}>Rate</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {data.by_branch.map((row) => (
                        <tr key={row.branch}>
                          <td className={tdCls + " font-medium text-slate-900"}>{row.branch}</td>
                          <td className={tdCls}>{row.students}</td>
                          <td className={tdCls}>{row.with_application}</td>
                          <td className={tdCls}>{row.placed}</td>
                          <td className={tdCls}>{formatRate(row.placement_rate)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </>
            )}
          </section>
        </div>
      )}
    </div>
  );
}
