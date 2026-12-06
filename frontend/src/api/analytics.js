import { http } from "./client.js";

// Company (own drives) or admin: where one drive's applicants stand right now,
// plus assessment, interview and resume-match numbers. Counts only.
export async function getDrivePipeline(driveId) {
  const res = await http.get("/analytics/drive/" + driveId + "/pipeline");
  return res.data;
}

// Admin only: placement numbers for the whole institution. `batchYear` is
// optional (null/undefined = every batch).
export async function getInstitutionSummary(batchYear) {
  const params = batchYear === null || batchYear === undefined ? {} : { batch_year: batchYear };
  const res = await http.get("/analytics/institution/summary", { params });
  return res.data;
}
