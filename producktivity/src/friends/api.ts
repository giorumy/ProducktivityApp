import { getSession, type UserRole } from "../auth/api";

const API_URL = import.meta.env.VITE_API_URL ?? "http://localhost:5001";

export type FriendStatus = "none" | "friends" | "request_sent" | "request_received";

export interface PublicUser {
  id: string;
  username: string;
  role: UserRole;
  // Profile fields; empty or the default color until the user edits their profile
  display_name?: string;
  avatar_color?: string;
}

export interface SearchResult extends PublicUser {
  status: FriendStatus;
}

export interface FriendRequest {
  id: string;
  user: PublicUser;
  created_at: string;
}

export interface FriendRequests {
  incoming: FriendRequest[];
  outgoing: FriendRequest[];
}

export interface FriendProject {
  id: string;
  title: string;
  due_date: string | null;
  completed: boolean;
  tasks_done: number;
  tasks_total: number;
}

// Pets come from the "pets" collection; show whatever fields they have.
export interface Pet {
  id: string;
  name?: string;
  type?: string;
  color?: string;
  level?: number;
  mood?: string;
  [field: string]: unknown;
}

export interface FriendProfile extends PublicUser {
  bio?: string;
  photo?: string | null;
  friends_since: string;
  projects: FriendProject[];
  pets: Pet[];
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const session = getSession();
  if (!session) throw new Error("Please sign in again.");

  const headers = new Headers(options.headers);
  headers.set("Authorization", `Bearer ${session.token}`);
  if (options.body) headers.set("Content-Type", "application/json");

  let response: Response;
  try {
    response = await fetch(`${API_URL}${path}`, { ...options, headers });
  } catch {
    throw new Error("Can't reach the server. Make sure the backend is running.");
  }
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.error ?? "Something went wrong. Try again.");
  return data as T;
}

export function searchUsers(query: string): Promise<SearchResult[]> {
  return request<SearchResult[]>(`/api/users/search?q=${encodeURIComponent(query)}`);
}

export function listFriends(): Promise<PublicUser[]> {
  return request<PublicUser[]>("/api/friends");
}

export function listRequests(): Promise<FriendRequests> {
  return request<FriendRequests>("/api/friends/requests");
}

export function sendRequest(username: string): Promise<FriendRequest> {
  return request<FriendRequest>("/api/friends/requests", {
    method: "POST",
    body: JSON.stringify({ username }),
  });
}

export function acceptRequest(requestId: string): Promise<PublicUser> {
  return request<PublicUser>(`/api/friends/requests/${requestId}/accept`, { method: "POST" });
}

export function declineRequest(requestId: string): Promise<void> {
  return request<void>(`/api/friends/requests/${requestId}/decline`, { method: "POST" });
}

export function cancelRequest(requestId: string): Promise<void> {
  return request<void>(`/api/friends/requests/${requestId}`, { method: "DELETE" });
}

export function removeFriend(friendId: string): Promise<void> {
  return request<void>(`/api/friends/${friendId}`, { method: "DELETE" });
}

export function getFriendProfile(friendId: string): Promise<FriendProfile> {
  return request<FriendProfile>(`/api/friends/${friendId}`);
}
