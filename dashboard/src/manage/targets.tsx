import { useState } from "react";
import { api, post } from "../api";
import { Literal } from "../components/marks";
import { text } from "../format";
import { Ask, Check, Field, Fold, Form, filled, mayHaveChanged, Status, useSend, type Sender } from "./parts";

export type Changes = { slug: string; onChanged: () => void };

/** Left out means that the server's own setting decides. */
const LOOKUP: Record<string, { words: string; body: { resolve?: boolean } }> = {
  default: { words: "As set on the server", body: {} }, yes: { words: "Yes", body: { resolve: true } }, no: { words: "No", body: { resolve: false } },
};
export const lookup = (choice: string) => LOOKUP[choice]!.body;
export function Lookup({ value, onChange }: { value: string; onChange: (value: string) => void }) {
  return (
    <label className="field"><span>Look up the address of a host name</span>
      <select value={value} onChange={(e) => onChange(e.target.value)}>{Object.entries(LOOKUP).map(([v, { words }]) => <option key={v} value={v}>{words}</option>)}</select>
    </label>
  );
}

function Add({ slug, onChanged }: Changes) {
  const sender = useSend();
  const [target, setTarget] = useState("");
  const [notes, setNotes] = useState("");
  const [scoped, setScoped] = useState(false);
  const [resolve, setResolve] = useState("default");
  /** The target that was refused and that the current rules do not put in scope. */
  const [outside, setOutside] = useState<string>();
  const change = <T,>(set: (value: T) => void) => (value: T) => {
    set(value);
    setOutside(undefined);
  };
  const add = async (toScope: boolean) => {
    const name = target.trim();
    if (!name) return sender.say("Write a target first.");
    const answer = await sender.send(api.targets(slug), { target: name, ...(toScope && { add_to_scope: true }), ...lookup(resolve), ...filled({ notes }) }, {
      asking: toScope ? "add a scope rule for the target, and the target" : "add the target", not: "The target was not added.",
      done: (a) => `Added ${text(a.canonical) || name}. ${a.in_scope === true ? "It is in scope." : a.in_scope === false ? "It is not in scope." : "The server did not say if it is in scope."}`,
    });
    if (!answer) return;
    setOutside(undefined);
    if (answer.kind === "accepted") {
      setTarget("");
      setNotes("");
      setScoped(false);
    } else if (answer.kind === "refused" && !toScope) {
      // Every refusal has the same status, so the read-only preview is asked whether the scope is the reason.
      const preview = await post(api.scopeCheck(slug), { value: name, ...lookup(resolve) });
      if (preview.kind === "accepted" && preview.body.in_scope === false) setOutside(name);
    }
    if (mayHaveChanged(answer)) onChanged();
  };
  return (
    <Form label="Add target" onSend={() => void add(scoped)}>
      <Field label="Target (required)" hint="An address or a host name." value={target} onChange={change(setTarget)} />
      <Field label="Notes" value={notes} onChange={setNotes} />
      <Lookup value={resolve} onChange={change(setResolve)} />
      <Check label="Also add a scope rule that includes exactly this target" checked={scoped} onChange={change(setScoped)} />
      <button>Add target</button>
      <Status sender={sender} />
      {outside && outside === target.trim() && (
        <div role="group" aria-labelledby="outside-ask" className="confirm">
          <p id="outside-ask"><strong><Literal value={outside} /> is not in scope.</strong> You can add a rule that includes exactly this target, and the target with it. Do this only if your authorisation covers it. A rule that excludes it still wins.</p>
          <div className="choices"><button type="button" onClick={() => void add(true)}>Add this target to the scope</button></div>
        </div>
      )}
    </Form>
  );
}
export const AddTarget = (props: Changes) => <Fold label="Add target"><Add {...props} /></Fold>;

/** One IPv4 or IPv6 address. Never a range or a name. */
export function isAddress(value: string) {
  const v4 = value.split(".");
  if (v4.length === 4) return v4.every((n) => /^(0|[1-9]\d{0,2})$/.test(n) && Number(n) <= 255);
  return /^[0-9a-f:]+$/i.test(value) && value.includes(":") && URL.canParse(`http://[${value}]/`);
}

function Repin({ slug, target, sender, onChanged, onClose }: Changes & { target: string; sender: Sender; onClose: () => void }) {
  const [ip, setIp] = useState("");
  const [wrong, setWrong] = useState("");
  const address = ip.trim();
  // The address becomes a scope rule, so a range or a name is stopped here as well as by the server (handoff.md, S2).
  const ready = () => {
    setWrong(isAddress(address) ? "" : address ? "This is not a single IP address. Nothing was sent." : "Write an address first.");
    return isAddress(address);
  };
  const repin = async () => {
    const answer = await sender.send(api.repin(slug), { target, ip: address }, {
      asking: `point ${target} to ${address}`, not: "The target was not re-pinned.",
      done: (a) => `${text(a.canonical) || target} now points to ${text(a.address) || address}, and a rule includes that address.`,
    });
    if (mayHaveChanged(answer)) onChanged();
  };
  return (
    <Ask title={<>Re-pin <Literal value={target} /></>} confirm="Re-pin" ready={ready} onConfirm={() => void repin()} onClose={onClose}>
      <p>Points the target to a new address. <strong>The address is also added to the scope.</strong></p>
      <Field label="New IP address" value={ip} onChange={setIp} />
      <p role="alert">{wrong}</p>
    </Ask>
  );
}

/** What can be done with a listed target. Purging stays on the command line. */
export function TargetActions({ slug, target, sender, onChanged }: Changes & { target: string; sender: Sender }) {
  const [asking, setAsking] = useState<"archive" | "repin">();
  const close = () => setAsking(undefined);
  const archive = async () => {
    const answer = await sender.send(api.archive(slug), { target }, {
      asking: `archive ${target}`, not: "The target was not archived.",
      done: (a) => `${a.changed === false ? "Already archived" : "Archived"}: ${text(a.canonical) || target}. Add it again to bring it back.`,
    });
    if (mayHaveChanged(answer)) onChanged();
  };
  return (
    <span className="row-actions">
      <button type="button" className="plain" aria-label={`Re-pin ${target}`} onClick={() => setAsking("repin")}>Re-pin</button>
      <button type="button" className="plain" aria-label={`Archive ${target}`} onClick={() => setAsking("archive")}>Archive</button>
      {asking === "archive" && (
        <Ask title={<>Archive <Literal value={target} />?</>} confirm="Archive" onConfirm={() => void archive()} onClose={close}>
          <p>It leaves the list of targets. Nothing is deleted, and adding the target again brings it back.</p>
        </Ask>
      )}
      {asking === "repin" && <Repin slug={slug} target={target} sender={sender} onChanged={onChanged} onClose={close} />}
    </span>
  );
}
