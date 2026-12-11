import type { User } from "./authContext";

/** Mirrors the backend rule: admins manage every tender, a buyer manages the tenders they created. */
export function canManageTender(user: User | null, creatorId: number | null | undefined): boolean {
  if (!user) return false;
  if (user.role === "admin") return true;
  return user.role === "buyer" && creatorId === user.id;
}
