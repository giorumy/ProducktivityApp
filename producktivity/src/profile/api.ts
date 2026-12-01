// Talks to the backend's profile and account routes (backend/profile.py).

import { getSession, updateSessionUser, type User, type UserRole } from "../auth/api";

const API_URL = import.meta.env.VITE_API_URL ?? "http://localhost:5001";

// Must match AVATAR_COLORS in backend/profile.py
export const AVATAR_COLORS = [
  "#1f5e63",
  "#2c7c80",
  "#f2a33a",
  "#d1603d",
  "#7a5cc2",
  "#3f7f3a",
  "#c2417a",
  "#4a6fa5",
] as const;

export const DISPLAY_NAME_MAX = 40;
export const BIO_MAX = 160;

export interface ProfileStats {
  tasks_completed: number;
  friends: number;
  projects: number;
}

export interface Profile {
  id: string;
  username: string;
  email: string;
  role: UserRole;
  display_name: string;
  bio: string;
  avatar_color: string;
  photo: string | null;
  created_at: string | null;
  stats: ProfileStats;
}

export type ProfileChanges = Partial<Pick<Profile, "display_name" | "bio" | "avatar_color" | "photo">>;

export type ProfileField = "display_name" | "bio" | "avatar_color" | "photo" | "username" | "email"
  | "current_password" | "new_password";

export class ProfileError extends Error {
  field?: ProfileField;

  constructor(message: string, field?: ProfileField) {
    super(message);
    this.name = "ProfileError";
    this.field = field;
  }
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const session = getSession();
  if (!session) throw new ProfileError("Please sign in again.");

  const headers = new Headers(options.headers);
  headers.set("Authorization", `Bearer ${session.token}`);
  if (options.body) headers.set("Content-Type", "application/json");

  let response: Response;
  try {
    response = await fetch(`${API_URL}${path}`, { ...options, headers });
  } catch {
    throw new ProfileError("Can't reach the server. Make sure the backend is running.");
  }
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new ProfileError(data.error ?? "Something went wrong. Try again.", data.field);
  }
  return data as T;
}

export function getProfile(): Promise<Profile> {
  return request<Profile>("/api/profile");
}

export function updateProfile(changes: ProfileChanges): Promise<Profile> {
  return request<Profile>("/api/profile", { method: "PATCH", body: JSON.stringify(changes) });
}

export async function updateAccount(changes: { username?: string; email?: string }): Promise<User> {
  const { user } = await request<{ user: User }>("/api/account", {
    method: "PATCH",
    body: JSON.stringify(changes),
  });
  updateSessionUser(user);
  return user;
}

export function changePassword(currentPassword: string, newPassword: string): Promise<void> {
  return request<void>("/api/account/password", {
    method: "POST",
    body: JSON.stringify({ current_password: currentPassword, new_password: newPassword }),
  });
}

// Shrinks a picked image to a square JPEG (cropped from the center) so uploads stay small
export function resizePhoto(file: File, size = 256): Promise<string> {
  return new Promise((resolve, reject) => {
    if (!file.type.startsWith("image/")) {
      reject(new ProfileError("Choose an image file (PNG, JPEG or WebP).", "photo"));
      return;
    }
    const url = URL.createObjectURL(file);
    const image = new Image();
    image.onload = () => {
      const side = Math.min(image.width, image.height);
      const canvas = document.createElement("canvas");
      canvas.width = size;
      canvas.height = size;
      const context = canvas.getContext("2d");
      URL.revokeObjectURL(url);
      if (!context) {
        reject(new ProfileError("Your browser couldn't process that image.", "photo"));
        return;
      }
      context.drawImage(
        image,
        (image.width - side) / 2,
        (image.height - side) / 2,
        side,
        side,
        0,
        0,
        size,
        size,
      );
      resolve(canvas.toDataURL("image/jpeg", 0.85));
    };
    image.onerror = () => {
      URL.revokeObjectURL(url);
      reject(new ProfileError("That image couldn't be opened. Try another file.", "photo"));
    };
    image.src = url;
  });
}
