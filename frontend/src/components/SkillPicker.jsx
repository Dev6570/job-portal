import { useState } from "react";
import { addSkill, filterSkills, MAX_REQUIRED_SKILLS, removeSkill } from "../utils/resume.js";
import { inputCls } from "./styles.js";
import Badge from "./Badge.jsx";

// Pick skills from a fixed list. Controlled: the parent owns `selected`.
// Only names from `options` can be chosen, which is what the server accepts.
export default function SkillPicker({ options, selected, onChange, max = MAX_REQUIRED_SKILLS, id = "skills" }) {
  const [query, setQuery] = useState("");
  const available = filterSkills(options, query, selected);
  const full = selected.length >= max;

  return (
    <div>
      {selected.length > 0 && (
        <ul className="mb-3 flex flex-wrap gap-1.5" aria-label="Chosen skills">
          {selected.map((name) => (
            <li key={name}>
              <button
                type="button"
                onClick={() => onChange(removeSkill(selected, name))}
                aria-label={"Remove " + name}
                className="inline-flex items-center gap-1 rounded-full bg-indigo-50 px-2.5 py-1 text-xs font-medium text-indigo-700 ring-1 ring-inset ring-indigo-600/20 transition hover:bg-indigo-100"
              >
                {name}
                <span aria-hidden="true" className="text-indigo-400">x</span>
              </button>
            </li>
          ))}
        </ul>
      )}

      <input
        id={id}
        type="text"
        className={inputCls}
        placeholder="Search skills, e.g. python"
        value={query}
        onChange={(e) => setQuery(e.target.value)}
        aria-label="Search skills"
      />
      <p className="mt-1 text-xs text-slate-500">
        {selected.length + " of " + max + " chosen"}
        {full ? ". Remove one to add another." : ""}
      </p>

      <ul className="mt-2 flex max-h-40 flex-wrap gap-1.5 overflow-y-auto rounded-lg border border-slate-200 p-2" aria-label="Available skills">
        {available.length === 0 ? (
          <li className="px-1 text-xs text-slate-500">No matching skills</li>
        ) : (
          available.map((name) => (
            <li key={name}>
              <button
                type="button"
                disabled={full}
                onClick={() => onChange(addSkill(selected, name, max))}
                className="rounded-full border border-slate-300 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 transition hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-50"
              >
                {name}
              </button>
            </li>
          ))
        )}
      </ul>
    </div>
  );
}

// Read-only list of skills as small badges (drive lists). Renders nothing when empty.
export function SkillBadges({ skills }) {
  if (!skills || skills.length === 0) return null;
  return (
    <div className="mt-2 flex flex-wrap items-center gap-1">
      <span className="mr-1 text-xs font-medium text-slate-500">Skills wanted:</span>
      {skills.map((name) => (
        <Badge key={name} tone="indigo" className="normal-case">{name}</Badge>
      ))}
    </div>
  );
}
