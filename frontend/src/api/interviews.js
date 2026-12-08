import { http } from "./client.js";

// Company: offer a slot for one of its drives. 409 = overlaps another slot, 422 = bad times.
export async function createSlot(payload) {
  const res = await http.post("/interviews/slots", payload);
  return res.data;
}

// Company (own drives) or admin: every slot of a drive, earliest first.
export async function listDriveSlots(driveId) {
  const res = await http.get("/interviews/drive/" + driveId + "/slots");
  return res.data;
}

// Company: remove an unbooked slot. 409 = already booked.
export async function deleteSlot(slotId) {
  await http.delete("/interviews/slots/" + slotId);
}

// Student: applications at the interview stage, with the booked or still-open slots.
export async function listMyInterviews() {
  const res = await http.get("/interviews/me");
  return res.data;
}

// Student: book a slot with one of my applications. 409 = taken, past, or already booked.
export async function bookSlot(slotId, applicationId) {
  const res = await http.post("/interviews/" + slotId + "/book", { application_id: applicationId });
  return res.data;
}
