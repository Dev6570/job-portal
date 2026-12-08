import { http } from "./client.js";

// The fixed list of skill names the parser can detect and a drive can require.
export async function listSkills() {
  const res = await http.get("/skills");
  return res.data;
}

// Student: the skills found in my last upload. Resolves to null when I have
// not uploaded a resume yet; any other failure is still an error.
export async function getMyResume() {
  try {
    const res = await http.get("/students/me/resume");
    return res.data;
  } catch (err) {
    const detail = err && err.response && err.response.data && err.response.data.detail;
    if (err && err.response && err.response.status === 404 && detail === "No resume uploaded yet") {
      return null;
    }
    throw err;
  }
}

// Student: upload a PDF or .docx. The server reads it in memory, keeps only the
// skill names it finds, and throws the file away. Do NOT set a Content-Type
// header here: the browser must add the multipart boundary itself.
// Errors: 413 too large, 415 wrong type, 422 unreadable / password-protected / scanned.
export async function uploadResume(file) {
  const body = new FormData();
  body.append("file", file);
  const res = await http.post("/students/me/resume", body);
  return res.data;
}

// Student: forget the parsed skills (match scores on open applications are cleared).
export async function deleteMyResume() {
  await http.delete("/students/me/resume");
}
