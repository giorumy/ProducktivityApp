import { useEffect, useId, useState } from "react";
import type { FormEvent } from "react";
import { createPet, getMyPet, updatePet, type MyPet } from "./api";
import { DEFAULT_COLOR, DUCK_COLORS, colorInfo, type DuckColor } from "./colors";
import Duck from "./Duck";
import PondScene from "./PondScene";
import "./PetCompanion.css";

const NAME_MAX = 20;

interface PetCompanionProps {
  points: number | null;
}

type Status = "loading" | "ready" | "error";

function messageFrom(err: unknown, fallback: string) {
  return err instanceof Error ? err.message : fallback;
}

export default function PetCompanion({ points }: PetCompanionProps) {
  const nameId = useId();
  const [pet, setPet] = useState<MyPet | null>(null);
  const [status, setStatus] = useState<Status>("loading");
  const [loadKey, setLoadKey] = useState(0);
  const [loadError, setLoadError] = useState("");
  const [name, setName] = useState("");
  const [color, setColor] = useState<DuckColor>(DEFAULT_COLOR);
  const [editing, setEditing] = useState(false);
  const [saving, setSaving] = useState(false);
  const [formError, setFormError] = useState("");
  const [levelUp, setLevelUp] = useState<number | null>(null);

  useEffect(() => {
    let active = true;
    getMyPet()
      .then((loaded) => {
        if (!active) return;
        setPet(loaded);
        setStatus("ready");
      })
      .catch((err: unknown) => {
        if (!active) return;
        setLoadError(messageFrom(err, "Unable to load your duck."));
        setStatus("error");
      });
    return () => {
      active = false;
    };
  }, [loadKey]);

  // Send new points to the backend, which turns them into levels
  useEffect(() => {
    if (!pet || points === null || points <= pet.points) return;
    let active = true;
    updatePet({ points })
      .then((updated) => {
        if (!active) return;
        if (updated.level > pet.level) setLevelUp(updated.level);
        setPet(updated);
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, [pet, points]);

  function retry() {
    setStatus("loading");
    setLoadError("");
    setLoadKey((key) => key + 1);
  }

  async function adopt(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const trimmed = name.trim();
    if (!trimmed) {
      setFormError("Give your duck a name.");
      return;
    }
    setSaving(true);
    setFormError("");
    try {
      setPet(await createPet({ name: trimmed, color, points: points ?? 0 }));
    } catch (err) {
      setFormError(messageFrom(err, "Unable to adopt your duck."));
    } finally {
      setSaving(false);
    }
  }

  function startEditing() {
    if (!pet) return;
    setName(pet.name);
    setColor(colorInfo(pet.color).key);
    setFormError("");
    setEditing(true);
  }

  async function saveEdits(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!pet) return;
    const trimmed = name.trim();
    if (!trimmed) {
      setFormError("Give your duck a name.");
      return;
    }
    if (trimmed === pet.name && color === pet.color) {
      setEditing(false);
      return;
    }
    setSaving(true);
    setFormError("");
    try {
      setPet(await updatePet({ name: trimmed, color }));
      setEditing(false);
    } catch (err) {
      setFormError(messageFrom(err, "Unable to save your changes."));
    } finally {
      setSaving(false);
    }
  }

  if (status === "loading") {
    return (
      <div className="pet" aria-busy="true">
        <PondScene />
        <div className="pet-card">
          <p className="pet-meta">Loading your duck…</p>
        </div>
      </div>
    );
  }

  if (status === "error") {
    return (
      <div className="pet">
        <PondScene />
        <div className="pet-card">
          <p className="pet-error" role="alert">{loadError}</p>
          <button type="button" className="dash-btn dash-btn-primary" onClick={retry}>
            Try again
          </button>
        </div>
      </div>
    );
  }

  const showForm = pet === null || editing;

  if (showForm) {
    return (
      <form className="pet" onSubmit={pet ? saveEdits : adopt}>
        <PondScene />
        <div className="pet-float">
          <div className="pet-duckwrap">
            <Duck className="pet-duck" color={color} mood={pet?.mood ?? "happy"} />
          </div>
        </div>
        <div className="pet-card">
          <h2 className="pet-name">{pet ? "Customize your duck" : "Adopt your duck"}</h2>
          {!pet && <p className="pet-meta">Finish tasks to earn points and help it grow.</p>}

          <div className="pet-field">
            <label className="pet-legend" htmlFor={nameId}>Name</label>
            <input
              id={nameId}
              className="dash-input"
              type="text"
              placeholder="Quackers"
              value={name}
              maxLength={NAME_MAX}
              autoComplete="off"
              onChange={(event) => setName(event.target.value)}
            />
          </div>
          <ColorPicker value={color} onChange={setColor} />

          {formError && <p className="pet-error" role="alert">{formError}</p>}
          <div className="pet-actions">
            <button type="submit" className="dash-btn dash-btn-primary" disabled={saving || !name.trim()}>
              {pet ? "Save" : "Adopt duck"}
            </button>
            {pet && (
              <button type="button" className="dash-btn dash-btn-quiet" onClick={() => setEditing(false)}>
                Cancel
              </button>
            )}
          </div>
        </div>
      </form>
    );
  }

  const span = Math.max(1, pet.next_level_at - pet.level_start);
  const percent = Math.min(100, Math.max(0, Math.round(((pet.points - pet.level_start) / span) * 100)));
  const remaining = Math.max(0, pet.next_level_at - pet.points);

  return (
    <div className="pet">
      <PondScene />
      <div className="pet-float">
        <div className="pet-duckwrap">
          <Duck className="pet-duck" color={pet.color} mood={pet.mood} animated />
        </div>
      </div>
      <div className="pet-card">
        <h2 className="pet-name">{pet.name}</h2>
        <p className="pet-meta">
          <span className="pet-badge">Level {pet.level}</span> Feeling {pet.mood}
        </p>
        <div className="pet-progress">
          <div
            className="pet-bar"
            role="progressbar"
            aria-valuemin={0}
            aria-valuemax={100}
            aria-valuenow={percent}
            aria-label={`Progress to level ${pet.level + 1}`}
          >
            <div className="pet-bar-fill" style={{ transform: `scaleX(${percent / 100})` }} />
          </div>
          <p className="pet-meta">{remaining} more points to level {pet.level + 1}</p>
        </div>
        <p className="pet-levelup" role="status">
          {levelUp !== null && `Level up! ${pet.name} is now level ${levelUp}.`}
        </p>
        <button type="button" className="dash-btn dash-btn-quiet" onClick={startEditing}>
          Customize
        </button>
      </div>
    </div>
  );
}

function ColorPicker({ value, onChange }: { value: DuckColor; onChange: (color: DuckColor) => void }) {
  const group = useId();
  return (
    <fieldset className="pet-field pet-colors">
      <legend className="pet-legend">Color</legend>
      <div className="pet-swatches">
        {DUCK_COLORS.map((option) => (
          <label key={option.key} className="pet-swatch">
            <input
              type="radio"
              name={group}
              value={option.key}
              checked={value === option.key}
              onChange={() => onChange(option.key)}
            />
            <span className="pet-swatch-dot" style={{ background: option.body }} aria-hidden="true" />
            <span className="pet-sr">{option.label}</span>
          </label>
        ))}
      </div>
    </fieldset>
  );
}
