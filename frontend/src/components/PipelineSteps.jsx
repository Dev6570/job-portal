import { pipelineSteps } from "../utils/applications.js";

const DOT_CLS = {
  done: "inline-flex h-5 w-5 items-center justify-center rounded-full bg-indigo-600 text-white",
  current: "inline-flex h-5 w-5 rounded-full border-2 border-indigo-600 bg-white ring-4 ring-indigo-100",
  upcoming: "inline-flex h-5 w-5 rounded-full border-2 border-slate-300 bg-white",
};

const LABEL_CLS = {
  done: "text-slate-600",
  current: "font-semibold text-indigo-700",
  upcoming: "text-slate-400",
};

// Horizontal progress bar for one application. Renders nothing for a status
// with no steps (rejected).
export default function PipelineSteps({ status }) {
  const steps = pipelineSteps(status);
  if (steps.length === 0) return null;

  return (
    <ol className="flex items-start" aria-label="Application progress">
      {steps.map((step, i) => {
        const last = i === steps.length - 1;
        return (
          <li key={step.key} className={"flex items-start " + (last ? "" : "flex-1")}>
            <span className="flex flex-col items-center gap-1.5">
              <span className={DOT_CLS[step.state]} aria-current={step.state === "current" ? "step" : undefined}>
                {step.state === "done" && (
                  <svg viewBox="0 0 20 20" className="h-3 w-3" fill="none" stroke="currentColor" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                    <path d="M4 10.5l4 4 8-9" />
                  </svg>
                )}
              </span>
              <span className={"text-xs " + LABEL_CLS[step.state]}>{step.label}</span>
            </span>
            {!last && (
              <span className={"mx-2 mt-2.5 h-0.5 flex-1 " + (step.state === "done" ? "bg-indigo-600" : "bg-slate-200")} aria-hidden="true" />
            )}
          </li>
        );
      })}
    </ol>
  );
}
