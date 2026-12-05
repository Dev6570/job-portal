import { http } from "./client.js";

// Any logged-in user: my newest notifications.
export async function listMyNotifications() {
  const res = await http.get("/notifications/me");
  return res.data;
}

export async function markNotificationRead(id) {
  const res = await http.patch("/notifications/" + id + "/read");
  return res.data;
}

export async function markAllNotificationsRead() {
  const res = await http.patch("/notifications/read-all");
  return res.data;
}
