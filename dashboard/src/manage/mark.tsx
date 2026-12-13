import { useState } from "react";
import { list } from "../format";
import { CLASSIFICATIONS, type Finding, type Report } from "../types";
import { Field, Form } from "./parts";

export type Mark = (finding: Finding, classification: string, note: string) => Promise<boolean>;
/** The contract's word for dropping the analyst's decision. */
export const CLEAR = "clear";
const CHOICES = [...CLASSIFICATIONS, "false_positive"];

/** The analyst's own classification of one result. Nothing is chosen for them. */
export function MarkForm({ finding, meanings, onMark }: { finding: Finding; meanings: NonNullable<Report["scales"]>["classifications"]; onMark: Mark }) {
  const [choice, setChoice] = useState("");
  const [note, setNote] = useState("");
  const meaning = choice === "false_positive" ? "It leaves the open results and is no longer counted there."
    : choice === CLEAR ? "The rule's own classification counts again."
    : list(meanings).find((m) => m.classification === choice)?.meaning;
  const save = async () => {
    if (await onMark(finding, choice, note.trim())) {
      setChoice("");
      setNote("");
    }
  };
  return (
    <Form label={`Classify ${finding.id}`} onSend={() => void save()}>
      <label className="field"><span>Your classification</span>
        <select value={choice} onChange={(e) => setChoice(e.target.value)}>
          <option value="">Choose</option>
          {CHOICES.map((c) => <option key={c}>{c}</option>)}
          {finding.analyst_classification && <option value={CLEAR}>Remove the analyst's classification</option>}
        </select>
        {meaning && <span className="note">{meaning}</span>}
      </label>
      <Field label="Note" hint="If you leave this empty, a note that is already stored stays." value={note} onChange={setNote} />
      <button>Save classification</button>
    </Form>
  );
}
