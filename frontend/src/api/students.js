import { http } from "./client.js";

// Student: update my own profile. `payload` comes from buildProfilePayload().
// Returns the refreshed user (same shape as GET /auth/me).
export async function updateMyProfile(payload) {
  const res = await http.patch("/students/me", payload);
  return res.data;
}
