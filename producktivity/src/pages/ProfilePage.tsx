import { useEffect, useRef, useState } from "react";
import type { ChangeEvent, FormEvent } from "react";
import type { User } from "../auth/api";
import Avatar from "../components/Avatar";
import {
  AVATAR_COLORS,
  BIO_MAX,
  DISPLAY_NAME_MAX,
  ProfileError,
  changePassword,
  getProfile,
  resizePhoto,
  updateAccount,
  updateProfile,
  type Profile,
  type ProfileField,
} from "../profile/api";
import "./ProfilePage.css";

interface ProfilePageProps {
  // Called after the username or email changes, so the sidebar shows the new name
  onAccountChange?: (user: User) => void;
}

type Errors = Partial<Record<ProfileField, string>>;
type Section = "profile" | "account" | "password";

const ROLE_LABEL = { member: "Member", project_leader: "Project leader" } as const;
const COLOR_NAMES: Record<string, string> = {
  "#1f5e63": "Pond",
  "#2c7c80": "Teal",
  "#f2a33a": "Duck bill",
  "#d1603d": "Clay",
  "#7a5cc2": "Violet",
  "#3f7f3a": "Lily pad",
  "#c2417a": "Berry",
  "#4a6fa5": "Sky",
};

function errorFor(err: unknown): { field?: ProfileField; message: string } {
  if (err instanceof ProfileError) return { field: err.field, message: err.message };
  return { message: "Something went wrong. Try again." };
}

function memberSince(createdAt: string | null): string {
  if (!createdAt) return "";
  return new Date(createdAt).toLocaleDateString(undefined, { month: "long", year: "numeric" });
}

export default function ProfilePage({ onAccountChange }: ProfilePageProps) {
  const [profile, setProfile] = useState<Profile | null>(null);
  const [loadError, setLoadError] = useState("");

  // Edit profile form
  const [displayName, setDisplayName] = useState("");
  const [bio, setBio] = useState("");
  const [color, setColor] = useState<string>(AVATAR_COLORS[0]);
  const [photo, setPhoto] = useState<string | null>(null);

  // Account form
  const [username, setUsername] = useState("");
  const [email, setEmail] = useState("");

  // Password form
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");

  const [errors, setErrors] = useState<Record<Section, Errors>>({ profile: {}, account: {}, password: {} });
  const [formError, setFormError] = useState<Partial<Record<Section, string>>>({});
  const [saved, setSaved] = useState<Partial<Record<Section, string>>>({});
  const [saving, setSaving] = useState<Section | null>(null);
  const fileInput = useRef<HTMLInputElement>(null);

  function fillForms(loaded: Profile) {
    setProfile(loaded);
    setDisplayName(loaded.display_name);
    setBio(loaded.bio);
    setColor(loaded.avatar_color);
    setPhoto(loaded.photo);
    setUsername(loaded.username);
    setEmail(loaded.email);
  }

  useEffect(() => {
    let active = true;
    getProfile()
      .then((loaded) => {
        if (active) fillForms(loaded);
      })
      .catch((err: unknown) => {
        if (active) setLoadError(errorFor(err).message);
      });
    return () => {
      active = false;
    };
  }, []);

  function clearFeedback(section: Section) {
    setErrors((current) => ({ ...current, [section]: {} }));
    setFormError((current) => ({ ...current, [section]: undefined }));
    setSaved((current) => ({ ...current, [section]: undefined }));
  }

  function showError(section: Section, err: unknown) {
    const { field, message } = errorFor(err);
    if (field) {
      setErrors((current) => ({ ...current, [section]: { [field]: message } }));
    } else {
      setFormError((current) => ({ ...current, [section]: message }));
    }
  }

  async function pickPhoto(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;
    clearFeedback("profile");
    try {
      setPhoto(await resizePhoto(file));
    } catch (err) {
      showError("profile", err);
    }
  }

  async function saveProfile(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!profile) return;
    clearFeedback("profile");
    setSaving("profile");
    try {
      const updated = await updateProfile({ display_name: displayName, bio, avatar_color: color, photo });
      fillForms(updated);
      setSaved((current) => ({ ...current, profile: "Profile saved." }));
    } catch (err) {
      showError("profile", err);
    } finally {
      setSaving(null);
    }
  }

  async function saveAccount(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!profile) return;
    clearFeedback("account");
    const changes: { username?: string; email?: string } = {};
    if (username.trim() !== profile.username) changes.username = username.trim();
    if (email.trim().toLowerCase() !== profile.email) changes.email = email.trim();
    if (Object.keys(changes).length === 0) {
      setFormError((current) => ({ ...current, account: "Change your username or email first." }));
      return;
    }
    setSaving("account");
    try {
      const user = await updateAccount(changes);
      setProfile({ ...profile, username: user.username, email: user.email });
      setUsername(user.username);
      setEmail(user.email);
      setSaved((current) => ({ ...current, account: "Account updated." }));
      onAccountChange?.(user);
    } catch (err) {
      showError("account", err);
    } finally {
      setSaving(null);
    }
  }

  async function savePassword(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    clearFeedback("password");
    if (newPassword !== confirmPassword) {
      setErrors((current) => ({ ...current, password: { new_password: "The new passwords don't match." } }));
      return;
    }
    setSaving("password");
    try {
      await changePassword(currentPassword, newPassword);
      setCurrentPassword("");
      setNewPassword("");
      setConfirmPassword("");
      setSaved((current) => ({ ...current, password: "Password updated." }));
    } catch (err) {
      showError("password", err);
    } finally {
      setSaving(null);
    }
  }

  if (loadError) {
    return <p className="profile__alert profile__alert--error" role="alert">{loadError}</p>;
  }
  if (!profile) {
    return <p className="profile__muted">Loading your profile…</p>;
  }

  const shownName = profile.display_name || profile.username;
  const draftName = displayName.trim() || profile.username;
  const since = memberSince(profile.created_at);

  return (
    <div className="profile">
      <section className="profile__card profile__hero" aria-label="Your profile">
        <Avatar name={shownName} color={profile.avatar_color} photo={profile.photo} size={104} />
        <div className="profile__identity">
          <h2 className="profile__name">{shownName}</h2>
          <p className="profile__handle">
            @{profile.username} · {ROLE_LABEL[profile.role] ?? "Member"}
          </p>
          {profile.bio ? (
            <p className="profile__bio">{profile.bio}</p>
          ) : (
            <p className="profile__muted">No bio yet. Add one below so friends know what you're working on.</p>
          )}
          {since && <p className="profile__muted">Member since {since}</p>}
        </div>
        <dl className="profile__stats">
          <div>
            <dt>Tasks done</dt>
            <dd>{profile.stats.tasks_completed}</dd>
          </div>
          <div>
            <dt>Friends</dt>
            <dd>{profile.stats.friends}</dd>
          </div>
          <div>
            <dt>Projects</dt>
            <dd>{profile.stats.projects}</dd>
          </div>
        </dl>
      </section>

      <form className="profile__card" onSubmit={saveProfile} noValidate aria-labelledby="edit-profile-heading">
        <h3 id="edit-profile-heading" className="profile__heading">Edit profile</h3>
        <p className="profile__muted">Friends see your name, photo and bio.</p>
        {formError.profile && <p className="profile__alert profile__alert--error" role="alert">{formError.profile}</p>}

        <div className="profile__photo-row">
          <Avatar name={draftName} color={color} photo={photo} size={72} />
          <div className="profile__photo-actions">
            <input
              ref={fileInput}
              className="profile__sr"
              type="file"
              accept="image/png,image/jpeg,image/webp"
              id="profile-photo"
              onChange={(event) => void pickPhoto(event)}
            />
            <button type="button" className="profile__button" onClick={() => fileInput.current?.click()}>
              {photo ? "Change photo" : "Upload photo"}
            </button>
            {photo && (
              <button type="button" className="profile__button profile__button--quiet" onClick={() => setPhoto(null)}>
                Remove photo
              </button>
            )}
          </div>
        </div>
        {errors.profile.photo && <p className="profile__error" role="alert">{errors.profile.photo}</p>}

        <fieldset className="profile__colors">
          <legend className="profile__label">Avatar color</legend>
          <p className="profile__hint">{photo ? "Shown if you remove your photo." : "Shown behind your initials."}</p>
          <div className="profile__swatches">
            {AVATAR_COLORS.map((option) => (
              <label key={option} className="profile__swatch" title={COLOR_NAMES[option]}>
                <input
                  type="radio"
                  name="avatar-color"
                  value={option}
                  checked={color === option}
                  onChange={() => setColor(option)}
                />
                <span style={{ backgroundColor: option }} />
                <span className="profile__sr">{COLOR_NAMES[option]}</span>
              </label>
            ))}
          </div>
        </fieldset>

        <div className="profile__field">
          <label className="profile__label" htmlFor="profile-display-name">Display name</label>
          <input
            id="profile-display-name"
            className="profile__input"
            maxLength={DISPLAY_NAME_MAX}
            placeholder={profile.username}
            value={displayName}
            onChange={(event) => setDisplayName(event.target.value)}
            aria-invalid={!!errors.profile.display_name}
            aria-describedby="profile-display-name-hint"
          />
          <p id="profile-display-name-hint" className={errors.profile.display_name ? "profile__error" : "profile__hint"}>
            {errors.profile.display_name ?? "Leave empty to show your username."}
          </p>
        </div>

        <div className="profile__field">
          <label className="profile__label" htmlFor="profile-bio">Bio</label>
          <textarea
            id="profile-bio"
            className="profile__input profile__textarea"
            maxLength={BIO_MAX}
            rows={3}
            placeholder="What are you working toward?"
            value={bio}
            onChange={(event) => setBio(event.target.value)}
            aria-invalid={!!errors.profile.bio}
            aria-describedby="profile-bio-hint"
          />
          <p id="profile-bio-hint" className={errors.profile.bio ? "profile__error" : "profile__hint"}>
            {errors.profile.bio ?? `${bio.length} of ${BIO_MAX} characters`}
          </p>
        </div>

        <div className="profile__submit-row">
          <button type="submit" className="profile__button profile__button--primary" disabled={saving === "profile"}>
            {saving === "profile" ? "Saving…" : "Save profile"}
          </button>
          {saved.profile && <p className="profile__saved" role="status">{saved.profile}</p>}
        </div>
      </form>

      <form className="profile__card" onSubmit={saveAccount} noValidate aria-labelledby="account-heading">
        <h3 id="account-heading" className="profile__heading">Account settings</h3>
        {formError.account && <p className="profile__alert profile__alert--error" role="alert">{formError.account}</p>}

        <div className="profile__field">
          <label className="profile__label" htmlFor="profile-username">Username</label>
          <input
            id="profile-username"
            className="profile__input"
            autoComplete="username"
            value={username}
            onChange={(event) => setUsername(event.target.value)}
            aria-invalid={!!errors.account.username}
            aria-describedby="profile-username-hint"
          />
          <p id="profile-username-hint" className={errors.account.username ? "profile__error" : "profile__hint"}>
            {errors.account.username ?? "3–20 letters, numbers, or underscores. Friends find you by this."}
          </p>
        </div>

        <div className="profile__field">
          <label className="profile__label" htmlFor="profile-email">Email</label>
          <input
            id="profile-email"
            className="profile__input"
            type="email"
            autoComplete="email"
            value={email}
            onChange={(event) => setEmail(event.target.value)}
            aria-invalid={!!errors.account.email}
            aria-describedby="profile-email-hint"
          />
          <p id="profile-email-hint" className={errors.account.email ? "profile__error" : "profile__hint"}>
            {errors.account.email ?? "You log in with this. Only you can see it."}
          </p>
        </div>

        <div className="profile__submit-row">
          <button type="submit" className="profile__button profile__button--primary" disabled={saving === "account"}>
            {saving === "account" ? "Saving…" : "Save account"}
          </button>
          {saved.account && <p className="profile__saved" role="status">{saved.account}</p>}
        </div>
      </form>

      <form className="profile__card" onSubmit={savePassword} noValidate aria-labelledby="password-heading">
        <h3 id="password-heading" className="profile__heading">Change password</h3>
        {formError.password && <p className="profile__alert profile__alert--error" role="alert">{formError.password}</p>}

        <div className="profile__field">
          <label className="profile__label" htmlFor="profile-current-password">Current password</label>
          <input
            id="profile-current-password"
            className="profile__input"
            type="password"
            autoComplete="current-password"
            value={currentPassword}
            onChange={(event) => setCurrentPassword(event.target.value)}
            aria-invalid={!!errors.password.current_password}
            aria-describedby={errors.password.current_password ? "profile-current-password-error" : undefined}
          />
          {errors.password.current_password && (
            <p id="profile-current-password-error" className="profile__error">{errors.password.current_password}</p>
          )}
        </div>

        <div className="profile__field">
          <label className="profile__label" htmlFor="profile-new-password">New password</label>
          <input
            id="profile-new-password"
            className="profile__input"
            type="password"
            autoComplete="new-password"
            value={newPassword}
            onChange={(event) => setNewPassword(event.target.value)}
            aria-invalid={!!errors.password.new_password}
            aria-describedby="profile-new-password-hint"
          />
          <p id="profile-new-password-hint" className={errors.password.new_password ? "profile__error" : "profile__hint"}>
            {errors.password.new_password ?? "At least 8 characters, with a letter and a number."}
          </p>
        </div>

        <div className="profile__field">
          <label className="profile__label" htmlFor="profile-confirm-password">Confirm new password</label>
          <input
            id="profile-confirm-password"
            className="profile__input"
            type="password"
            autoComplete="new-password"
            value={confirmPassword}
            onChange={(event) => setConfirmPassword(event.target.value)}
          />
        </div>

        <div className="profile__submit-row">
          <button
            type="submit"
            className="profile__button profile__button--primary"
            disabled={saving === "password" || !currentPassword || !newPassword || !confirmPassword}
          >
            {saving === "password" ? "Updating…" : "Update password"}
          </button>
          {saved.password && <p className="profile__saved" role="status">{saved.password}</p>}
        </div>
      </form>
    </div>
  );
}
