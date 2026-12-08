import { http } from "./client.js";

// Company: attach a multiple-choice test to one of its own drives (one per drive).
// 409 = the drive already has one, 422 = a question is malformed.
export async function createAssessment(payload) {
  const res = await http.post("/assessments", payload);
  return res.data;
}

// Company (own drives) or admin: the drive's assessment WITH the answer key.
// Resolves to null when the drive simply has no assessment yet. Any other 404
// (for example "Drive not found") is still an error.
export async function getDriveAssessment(driveId) {
  try {
    const res = await http.get("/assessments/drive/" + driveId);
    return res.data;
  } catch (err) {
    const detail = err && err.response && err.response.data && err.response.data.detail;
    if (err && err.response && err.response.status === 404 && detail === "This drive has no assessment") {
      return null;
    }
    throw err;
  }
}

// Company (own drives) or admin: every student's score, best first.
export async function getAssessmentResults(assessmentId) {
  const res = await http.get("/assessments/" + assessmentId + "/results");
  return res.data;
}

// Student: assessments I can take now, plus ones I have already finished.
export async function listMyAssessments() {
  const res = await http.get("/assessments/me");
  return res.data;
}

// Student: the questions WITHOUT answers. 403 = wrong stage, 409 = already submitted.
export async function getAssessmentToTake(assessmentId) {
  const res = await http.get("/assessments/" + assessmentId);
  return res.data;
}

// Student: send one answer per question (an option index, or null to skip).
// The server scores it and returns only the score. 409 = already submitted.
export async function submitAssessment(assessmentId, answers) {
  const res = await http.post("/assessments/" + assessmentId + "/submit", { answers });
  return res.data;
}
