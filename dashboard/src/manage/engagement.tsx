import { useState } from "react";
import { api } from "../api";
import { Literal } from "../components/marks";
import { MASK, text } from "../format";
import { navigate, paths } from "../router";
import type { EngagementDetail } from "../types";
import { Field, Fold, Form, filled, mayHaveChanged, Status, useSend } from "./parts";

const DATE = "YYYY-MM-DD, or with a time: 2026-11-25T16:00:00Z.";
const REFERENCE = "Stored as you write it. The engine's own checks decide if a job may start.";
/** Contract, G29. */
const CEILINGS = ["passive", "active_safe", "active_noisy", "intrusive"];
const EMPTY = { name: "", description: "", authorisation_ref: "", valid_from: "", valid_until: "" };
type Fields = typeof EMPTY;

function Shared({ fields, set }: { fields: Fields; set: (change: Partial<Fields>) => void }) {
  return (
    <>
      <Field label="Name" value={fields.name} onChange={(name) => set({ name })} />
      <Field label="Description" value={fields.description} onChange={(description) => set({ description })} />
      <Field label="Authorisation reference" hint={REFERENCE} value={fields.authorisation_ref} onChange={(authorisation_ref) => set({ authorisation_ref })} />
      <Field label="Valid from" hint={DATE} value={fields.valid_from} onChange={(valid_from) => set({ valid_from })} />
      <Field label="Valid until" hint={DATE} value={fields.valid_until} onChange={(valid_until) => set({ valid_until })} />
    </>
  );
}

function New() {
  const sender = useSend();
  const [slug, setSlug] = useState("");
  const [fields, setFields] = useState(EMPTY);
  const create = async () => {
    if (!slug.trim()) return sender.say("Write a short name first.");
    const answer = await sender.send(api.overview(), { slug: slug.trim(), ...filled(fields) },
      { asking: "create the engagement", done: () => "Created.", not: "No engagement was created." });
    if (answer?.kind === "accepted" && answer.body.slug) navigate(paths.engagement(String(answer.body.slug)));
  };
  return (
    <Form label="New engagement" onSend={() => void create()}>
      <Field label="Short name (required)" hint="Used in addresses and on the command line. It cannot be changed here later." value={slug} onChange={setSlug} />
      <Shared fields={fields} set={(change) => setFields((f) => ({ ...f, ...change }))} />
      <button>Create engagement</button>
      <Status sender={sender} />
    </Form>
  );
}
export const NewEngagement = () => <Fold label="New engagement"><New /></Fold>;

type Stored = Fields & { max_safety: string };
const LABELS: Record<keyof Stored, string> = { name: "name", description: "description", authorisation_ref: "authorisation reference", valid_from: "start date", valid_until: "end date", max_safety: "highest level" };

/** What to send: only what differs from what is stored. An emptied field is named in `clear`, never sent empty. */
export function changes(stored: Stored, edited: Stored): { body: Record<string, unknown>; problem?: string } {
  const body: Record<string, unknown> = {};
  const clear: string[] = [];
  for (const key of Object.keys(LABELS) as (keyof Stored)[]) {
    const value = edited[key].trim();
    if (value === stored[key].trim()) continue;
    if (key === "name" && !value) return { body, problem: "The name cannot be empty." };
    // The mask stands for text this page never received. Saving it would overwrite the real value with the mask.
    if (value.includes(MASK)) return { body, problem: `Part of the ${LABELS[key]} is masked. Write the whole value, or leave the field as it was.` };
    if (value) body[key] = value;
    else clear.push(key);
  }
  if (clear.length) body.clear = clear;
  return { body, problem: Object.keys(body).length ? undefined : "Nothing to save. Nothing was changed in the form." };
}

function Edit({ slug, data, onChanged }: { slug: string; data: EngagementDetail; onChanged: () => void }) {
  const sender = useSend();
  const [edits, setEdits] = useState<Partial<Stored>>({});
  const stored = Object.fromEntries(Object.keys(LABELS).map((k) => [k, text(data[k as keyof Stored])])) as Stored;
  const edited = { ...stored, ...edits };
  const set = (change: Partial<Stored>) => setEdits((e) => ({ ...e, ...change }));
  const known = edited.max_safety === "" || CEILINGS.includes(edited.max_safety);
  const save = async () => {
    const { body, problem } = changes(stored, edited);
    if (problem) return sender.say(problem);
    const answer = await sender.send(api.engagement(slug), body, {
      asking: "save the changes", not: "Nothing was changed.", done: (a) => `Saved. Validity: ${text(a.validity) || "not supplied"}.`,
    });
    if (answer?.kind === "accepted") setEdits({});
    if (mayHaveChanged(answer)) onChanged();
  };
  return (
    <Form label="Edit engagement" onSend={() => void save()}>
      <p className="note">These are the stored values. Only what you change is sent. Empty a field to remove its value.</p>
      <Shared fields={edited} set={set} />
      <label className="field"><span>Highest level of action allowed</span>
        <select value={edited.max_safety} onChange={(e) => set({ max_safety: e.target.value })}>
          <option value="">No limit stored</option>
          {!known && <option>{edited.max_safety}</option>}
          {CEILINGS.map((c) => <option key={c}>{c}</option>)}
        </select>
      </label>
      <p>Validity: {data.validity ? <Literal value={data.validity} /> : "not supplied"}</p>
      <button>Save changes</button>
      <Status sender={sender} />
    </Form>
  );
}
export const EditEngagement = (props: { slug: string; data: EngagementDetail; onChanged: () => void }) => <Fold label="Edit engagement"><Edit {...props} /></Fold>;
