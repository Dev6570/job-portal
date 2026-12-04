import { http } from "./client.js";

// Student: apply to a drive. 403 = not eligible (detail says why), 409 = closed or already applied.
export async function applyToDrive(driveId) {
  const res = await http.post("/applications", { drive_id: driveId });
  return res.data;
}

// Student: my own applications, newest first.
export async function listMyApplications() {
  const res = await http.get("/applications/me");
  return res.data;
}

// Company (own drives) or admin: applicants of one drive.
export async function listDriveApplications(driveId) {
  const res = await http.get("/applications/drive/" + driveId);
  return res.data;
}

// Company: move an application to its next stage. 409 = not an allowed move.
export async function updateApplicationStatus(applicationId, status) {
  const res = await http.patch("/applications/" + applicationId + "/status", { status });
  return res.data;
}
