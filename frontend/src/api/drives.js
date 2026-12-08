import { http } from "./client.js";

// Company: post a drive. `payload` comes from buildDrivePayload().
export async function createDrive(payload) {
  const res = await http.post("/drives", payload);
  return res.data;
}

// Company: all of my own drives, any status.
export async function listMyDrives() {
  const res = await http.get("/drives/mine");
  return res.data;
}

// Company: "delete" = soft close (the row is kept on the server).
export async function closeDrive(driveId) {
  const res = await http.delete("/drives/" + driveId);
  return res.data;
}

// Student: open drives, each with eligibility = { eligible, reason }.
export async function listDrives() {
  const res = await http.get("/drives");
  return res.data;
}
