import { cardCls } from "./styles.js";

// One headline number with a label and an optional hint underneath.
export default function StatCard({ label, value, hint }) {
  return (
    <div className={cardCls + " p-5"}>
      <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">{label}</p>
      <p className="mt-2 text-3xl font-semibold tracking-tight text-slate-900">{value}</p>
      {hint && <p className="mt-1 text-xs text-slate-500">{hint}</p>}
    </div>
  );
}
