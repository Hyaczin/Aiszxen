import { useState } from "react";
import { api } from "../api";
import { Literal, Text } from "../components/marks";
import { list, text } from "../format";
import type { EngagementDetail, ScopeRule } from "../types";
import { Ask, Field, Fold, Form, filled, mayHaveChanged, Status, useSend, type Sender } from "./parts";
import { Lookup, lookup, type Changes } from "./targets";

const VALUE = "Address, range or host name (required)";
interface Rule { value: string; exclude: boolean }
const does = (exclude: boolean) => (exclude ? "excludes" : "includes");

function Rules({ title, none, rules, exclude, onRemove }: { title: string; none: string; rules: ScopeRule[] | undefined; exclude: boolean; onRemove: (rule: Rule) => void }) {
  const items = list(rules);
  return (
    <div>
      <h3>{title}</h3>
      {!rules ? <p className="empty">Not supplied by the backend.</p> : !items.length ? <p className="empty">{none}</p> : (
        <ul className="rules">
          {items.map((r, i) => (
            <li key={`${r.value} ${i}`}>
              <span><Literal value={r.value} />{r.note && <span className="sub"><Text value={r.note} /></span>}</span>
              <button type="button" className="plain" aria-label={`Remove the rule that ${does(exclude)} ${text(r.value)}`} onClick={() => onRemove({ value: text(r.value), exclude })}>Remove</button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

function AddRule({ slug, sender, onChanged }: Changes & { sender: Sender }) {
  const [value, setValue] = useState("");
  const [note, setNote] = useState("");
  const [exclude, setExclude] = useState<boolean>();
  const add = async () => {
    const name = value.trim();
    if (!name) return sender.say("Write an address, a range or a host name first.");
    if (exclude === undefined) return sender.say("Choose if the rule includes or excludes.");
    const answer = await sender.send(api.scope(slug), { value: name, exclude, ...filled({ note }) }, {
      asking: `add a rule that ${does(exclude)} ${name}`, not: "No rule was added.", done: (a) => `Stored: the rule that ${does(a.action === "exclude")} ${text(a.value) || name}.`,
    });
    if (answer?.kind === "accepted") {
      setValue("");
      setNote("");
    }
    if (mayHaveChanged(answer)) onChanged();
  };
  return (
    <Form label="Add scope rule" onSend={() => void add()}>
      <Field label={VALUE} value={value} onChange={setValue} />
      <fieldset>
        <legend>What the rule does</legend>
        <label className="mode"><input type="radio" name="rule" checked={exclude === true} onChange={() => setExclude(true)} /><span>Exclude<span className="sub">Always wins over a rule that includes.</span></span></label>
        <label className="mode"><input type="radio" name="rule" checked={exclude === false} onChange={() => setExclude(false)} /><span>Include<span className="sub">Only what your authorisation covers.</span></span></label>
      </fieldset>
      <Field label="Note" value={note} onChange={setNote} />
      <button>Add rule</button>
    </Form>
  );
}

/** Asks the server what it would decide. It changes nothing, and the answer belongs to the value that was asked. */
function CheckScope({ slug }: { slug: string }) {
  const sender = useSend();
  const [value, setValue] = useState("");
  const [resolve, setResolve] = useState("default");
  const [preview, setPreview] = useState<{ value: string; reasons: unknown[]; warnings: unknown[] }>();
  const change = (set: (value: string) => void) => (v: string) => {
    set(v);
    setPreview(undefined);
  };
  const check = async () => {
    const asked = value.trim();
    if (!asked) return sender.say("Write an address, a range or a host name first.");
    setPreview(undefined);
    const answer = await sender.send(api.scopeCheck(slug), { value: asked, ...lookup(resolve) }, {
      asking: "check the scope", not: "Nothing was decided.",
      done: (a) => `${asked}: ${a.in_scope === true ? "in scope" : a.in_scope === false ? "not in scope" : "no decision"}, by the rules stored now.`,
    });
    if (answer?.kind === "accepted") setPreview({ value: asked, reasons: list(answer.body.reasons as unknown[]), warnings: list(answer.body.warnings as unknown[]) });
  };
  return (
    <Form label="Check scope" onSend={() => void check()}>
      <Field label={VALUE} value={value} onChange={change(setValue)} />
      <Lookup value={resolve} onChange={change(setResolve)} />
      <button>Check</button>
      <Status sender={sender} />
      {preview?.value === value.trim() && (
        <div className="confirm">
          {preview.reasons.length > 0 && <ul className="lines">{preview.reasons.map((r, i) => <li key={i}><Text value={r} /></li>)}</ul>}
          {preview.warnings.map((w, i) => <p key={i}><strong>Warning:</strong> <Text value={w} /></p>)}
          <p className="note">A preview. Nothing was changed, and it is not a permission to act.</p>
        </div>
      )}
    </Form>
  );
}

export function ScopeEditor({ slug, scope, onChanged }: Changes & { scope: EngagementDetail["scope"] }) {
  const sender = useSend();
  const [removing, setRemoving] = useState<Rule>();
  const remove = async ({ value, exclude }: Rule) => {
    const answer = await sender.send(api.scopeRemove(slug), { value, exclude }, {
      asking: `remove the rule that ${does(exclude)} ${value}`, not: "The rule was not removed.", done: () => `Removed: the rule that ${does(exclude)} ${value}.`,
    });
    if (mayHaveChanged(answer)) onChanged();
  };
  return (
    <>
      <p>Exclusions always win.</p>
      <div className="grid gap-x-8 sm:grid-cols-2">
        <Rules title="Excluded" none="No rule excludes anything." rules={scope?.excludes} exclude onRemove={setRemoving} />
        <Rules title="Included" none="No rule includes anything, so nothing is in scope." rules={scope?.includes} exclude={false} onRemove={setRemoving} />
      </div>
      <Status sender={sender} />
      <Fold label="Add scope rule"><AddRule slug={slug} sender={sender} onChanged={onChanged} /></Fold>
      <Fold label="Check scope"><CheckScope slug={slug} /></Fold>
      {removing && (
        <Ask title={<>Remove the rule that {does(removing.exclude)} <Literal value={removing.value} />?</>} confirm="Remove rule" onConfirm={() => void remove(removing)} onClose={() => setRemoving(undefined)}>
          <p>{removing.exclude ? "What it excluded can then be in scope, if another rule includes it." : "What only this rule included is then no longer in scope."}</p>
        </Ask>
      )}
    </>
  );
}
