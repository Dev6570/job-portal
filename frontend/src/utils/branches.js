// Canonical branch names. The backend compares a student's branch to a drive's
// allowed branches case-insensitively but otherwise EXACTLY, so every place
// that collects a branch (the drive rule builder now, the register form later)
// must use values from this one list.
export const BRANCHES = [
  { value: "CSE", label: "CSE - Computer Science" },
  { value: "IT", label: "IT - Information Technology" },
  { value: "ECE", label: "ECE - Electronics & Communication" },
  { value: "EEE", label: "EEE - Electrical & Electronics" },
  { value: "ME", label: "ME - Mechanical" },
  { value: "CE", label: "CE - Civil" },
  { value: "CHE", label: "CHE - Chemical" },
];
