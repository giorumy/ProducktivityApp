import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import {
  acceptRequest,
  cancelRequest,
  declineRequest,
  getFriendProfile,
  listFriends,
  listRequests,
  removeFriend,
  searchUsers,
  sendRequest,
  type FriendProfile,
  type FriendRequests,
  type PublicUser,
  type SearchResult,
} from "../friends/api";
import Duck from "../pets/Duck";
import Avatar from "../components/Avatar";
import "./FriendsPanel.css";

const ROLE_LABEL = { member: "Member", project_leader: "Project leader" } as const;

const STATUS_LABEL: Record<SearchResult["status"], string> = {
  none: "",
  friends: "Friends",
  request_sent: "Request sent",
  request_received: "Wants to be friends",
};

export default function FriendsPanel() {
  const [friends, setFriends] = useState<PublicUser[]>([]);
  const [requests, setRequests] = useState<FriendRequests>({ incoming: [], outgoing: [] });
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<SearchResult[] | null>(null);
  const [profile, setProfile] = useState<FriendProfile | null>(null);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function refresh() {
    const [loadedFriends, loadedRequests] = await Promise.all([listFriends(), listRequests()]);
    setFriends(loadedFriends);
    setRequests(loadedRequests);
  }

  useEffect(() => {
    let active = true;
    Promise.all([listFriends(), listRequests()])
      .then(([loadedFriends, loadedRequests]) => {
        if (!active) return;
        setFriends(loadedFriends);
        setRequests(loadedRequests);
      })
      .catch((err: unknown) => {
        if (active) setError(err instanceof Error ? err.message : "Unable to load friends.");
      });
    return () => {
      active = false;
    };
  }, []);

  async function run(action: () => Promise<unknown>, success: string) {
    setBusy(true);
    setError("");
    setMessage("");
    try {
      await action();
      setMessage(success);
      await refresh();
      if (results && query.trim().length >= 2) setResults(await searchUsers(query.trim()));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Something went wrong.");
    } finally {
      setBusy(false);
    }
  }

  async function search(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const text = query.trim();
    if (text.length < 2) {
      setError("Type at least 2 characters to search.");
      return;
    }
    setError("");
    setMessage("");
    try {
      setResults(await searchUsers(text));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Search failed.");
    }
  }

  async function openProfile(friendId: string) {
    setError("");
    try {
      setProfile(await getFriendProfile(friendId));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to open this profile.");
    }
  }

  if (profile) {
    return (
      <section className="friends" aria-label={`${profile.username}'s profile`}>
        <button type="button" className="friends__link" onClick={() => setProfile(null)}>
          ← Back to friends
        </button>
        <div className="friends__card friends__profile-head">
          <Avatar
            name={profile.display_name || profile.username}
            color={profile.avatar_color}
            photo={profile.photo}
            size={88}
          />
          <div className="friends__profile-text">
            <p className="friends__eyebrow">{ROLE_LABEL[profile.role] ?? "Member"}</p>
            <h2 className="friends__name">{profile.display_name || profile.username}</h2>
            {profile.display_name && <p className="friends__muted">@{profile.username}</p>}
            {profile.bio && <p className="friends__bio">{profile.bio}</p>}
            <p className="friends__muted">
              Friends since {new Date(profile.friends_since).toLocaleDateString()}
            </p>
          </div>
        </div>

        <div className="friends__card">
          <h3 className="friends__heading">Pets</h3>
          {profile.pets.length === 0 ? (
            <p className="friends__muted">{profile.username} doesn't have a pet yet.</p>
          ) : (
            <ul className="friends__pets">
              {profile.pets.map((pet) => (
                <li key={pet.id} className="friends__pet">
                  <Duck className="friends__pet-duck" color={pet.color} mood={pet.mood} decorative />
                  <span className="friends__pet-text">
                    <span className="friends__pet-name">{pet.name ?? "Unnamed pet"}</span>
                    {pet.level !== undefined || pet.mood ? (
                      <span className="friends__muted">
                        {[pet.level !== undefined && `Level ${pet.level}`, pet.mood && `Feeling ${pet.mood}`]
                          .filter(Boolean)
                          .join(" · ")}
                      </span>
                    ) : (
                      pet.type && <span className="friends__muted">{String(pet.type)}</span>
                    )}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </div>

        <div className="friends__card">
          <h3 className="friends__heading">Projects</h3>
          {profile.projects.length === 0 ? (
            <p className="friends__muted">No projects yet.</p>
          ) : (
            <ul className="friends__list">
              {profile.projects.map((project) => {
                const percent = project.tasks_total === 0
                  ? 0
                  : Math.round((project.tasks_done / project.tasks_total) * 100);
                return (
                  <li key={project.id} className="friends__project">
                    <div className="friends__row">
                      <span className="friends__strong">{project.title}</span>
                      <span className="friends__muted">
                        {project.completed ? "Completed" : `${project.tasks_done} of ${project.tasks_total} tasks`}
                      </span>
                    </div>
                    <div
                      className="friends__bar"
                      role="progressbar"
                      aria-valuemin={0}
                      aria-valuemax={100}
                      aria-valuenow={percent}
                      aria-label={`${project.title} progress`}
                    >
                      <div className="friends__bar-fill" style={{ width: `${percent}%` }} />
                    </div>
                  </li>
                );
              })}
            </ul>
          )}
        </div>
      </section>
    );
  }

  return (
    <section className="friends" aria-label="Friends">
      {error && <p className="friends__error" role="alert">{error}</p>}
      {message && <p className="friends__message" role="status">{message}</p>}

      <div className="friends__card">
        <h3 className="friends__heading">Find people</h3>
        <form className="friends__search" onSubmit={search}>
          <input
            className="friends__input"
            type="search"
            placeholder="Search by username"
            aria-label="Search by username"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
          />
          <button type="submit" className="friends__button friends__button--primary">Search</button>
        </form>
        {results && (
          results.length === 0 ? (
            <p className="friends__muted">No users found.</p>
          ) : (
            <ul className="friends__list">
              {results.map((user) => (
                <li key={user.id} className="friends__row">
                  <span>
                    <span className="friends__strong">{user.username}</span>{" "}
                    <span className="friends__muted">· {ROLE_LABEL[user.role] ?? "Member"}</span>
                  </span>
                  {user.status === "none" ? (
                    <button
                      type="button"
                      className="friends__button"
                      disabled={busy}
                      onClick={() => void run(() => sendRequest(user.username), `Friend request sent to ${user.username}.`)}
                    >
                      Add friend
                    </button>
                  ) : (
                    <span className="friends__tag">{STATUS_LABEL[user.status]}</span>
                  )}
                </li>
              ))}
            </ul>
          )
        )}
      </div>

      {requests.incoming.length > 0 && (
        <div className="friends__card">
          <h3 className="friends__heading">Friend requests ({requests.incoming.length})</h3>
          <ul className="friends__list">
            {requests.incoming.map((req) => (
              <li key={req.id} className="friends__row">
                <span className="friends__strong">{req.user.username}</span>
                <span className="friends__actions">
                  <button
                    type="button"
                    className="friends__button friends__button--primary"
                    disabled={busy}
                    onClick={() => void run(() => acceptRequest(req.id), `You and ${req.user.username} are now friends.`)}
                  >
                    Accept
                  </button>
                  <button
                    type="button"
                    className="friends__button"
                    disabled={busy}
                    onClick={() => void run(() => declineRequest(req.id), "Request declined.")}
                  >
                    Decline
                  </button>
                </span>
              </li>
            ))}
          </ul>
        </div>
      )}

      <div className="friends__card">
        <h3 className="friends__heading">My friends ({friends.length})</h3>
        {friends.length === 0 ? (
          <p className="friends__muted">No friends yet. Search for someone above.</p>
        ) : (
          <ul className="friends__list">
            {friends.map((friend) => (
              <li key={friend.id} className="friends__row">
                <button
                  type="button"
                  className="friends__link friends__person"
                  onClick={() => void openProfile(friend.id)}
                >
                  <Avatar name={friend.display_name || friend.username} color={friend.avatar_color} size={36} />
                  <span>{friend.display_name || friend.username}</span>
                </button>
                <button
                  type="button"
                  className="friends__button friends__button--quiet"
                  disabled={busy}
                  onClick={() => {
                    if (window.confirm(`Remove ${friend.username} from your friends?`)) {
                      void run(() => removeFriend(friend.id), `${friend.username} was removed.`);
                    }
                  }}
                >
                  Remove
                </button>
              </li>
            ))}
          </ul>
        )}
      </div>

      {requests.outgoing.length > 0 && (
        <div className="friends__card">
          <h3 className="friends__heading">Sent requests</h3>
          <ul className="friends__list">
            {requests.outgoing.map((req) => (
              <li key={req.id} className="friends__row">
                <span>
                  <span className="friends__strong">{req.user.username}</span>{" "}
                  <span className="friends__muted">· waiting</span>
                </span>
                <button
                  type="button"
                  className="friends__button friends__button--quiet"
                  disabled={busy}
                  onClick={() => void run(() => cancelRequest(req.id), "Request cancelled.")}
                >
                  Cancel
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}
    </section>
  );
}
