export const ROLES = { STUDENT: "student", COMPANY: "company", ADMIN: "admin" };

// Where each role lands after login. Frontend guards are UX only;
// the backend (require_role) is what actually enforces access.
export function homePathForRole(role) {
  switch (role) {
    case ROLES.ADMIN:
      return "/admin";
    case ROLES.COMPANY:
      return "/company";
    case ROLES.STUDENT:
      return "/student";
    default:
      return "/login";
  }
}

// Top-nav links per role. Admin has a single page, so no nav row.
export function navLinksForRole(role) {
  switch (role) {
    case ROLES.COMPANY:
      return [
        { to: "/company", label: "Dashboard", end: true },
        { to: "/company/drives", label: "Drives", end: false },
      ];
    case ROLES.STUDENT:
      return [
        { to: "/student", label: "Dashboard", end: true },
        { to: "/student/drives", label: "Drives", end: false },
        { to: "/student/applications", label: "Applications", end: false },
        { to: "/student/assessments", label: "Assessments", end: false },
        { to: "/student/interviews", label: "Interviews", end: false },
        { to: "/student/profile", label: "Profile", end: false },
      ];
    default:
      return [];
  }
}
