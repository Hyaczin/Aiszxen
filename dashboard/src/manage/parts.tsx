import { useCallback, useEffect, useRef, useState, type ReactNode, type SyntheticEvent } from "react";
import { flushSync } from "react-dom";
import { post, type Posted } from "../api";
import { Text } from "../components/marks";
import { fadeIn } from "../motion";

interface Words {
  /** Completes "Asking the server to …". */
  asking: string;
  done: (answer: Record<string, unknown>) => string;
  /** What did not happen after a refusal. */
  not: string;
  /** What a 404 says is missing, if not the engagement. */
  subject?: string;
}

/**
 * Sends one change and says how it ended. A refusal is shown in the server's own words. Nothing is ever sent
 * again by itself: after a lost answer we do not know if the change was made, so the person looks first.
 */
export function useSend() {
  const [line, setLine] = useState("");
  const status = useRef<HTMLParagraphElement>(null);
  const busy = useRef(false);
  const say = useCallback((words: string) => {
    flushSync(() => setLine(words));
    status.current?.focus();
  }, []);
  const send = useCallback(async (url: string, body: unknown, words: Words): Promise<Posted | undefined> => {
    if (busy.current) return undefined;
    busy.current = true;
    say(`Asking the server to ${words.asking}.`);
    const answer = await post(url, body);
    busy.current = false;
    if (answer.kind === "accepted") setLine(words.done(answer.body));
    else if (answer.kind === "unknown") setLine("Not confirmed. We do not know if the change was made, in full or in part. Look at what is stored before you try again.");
    else setLine(`Refused: ${answer.status === 404 ? `the server does not know this ${words.subject ?? "engagement"}.` : answer.detail}\n${words.not}`);
    return answer;
  }, [say]);
  return { line, say, send, status };
}
export type Sender = ReturnType<typeof useSend>;
/** True if something may have changed, so what is shown must be loaded again. */
export const mayHaveChanged = (answer: Posted | undefined) => !!answer && answer.kind !== "refused";

export const Status = ({ sender }: { sender: Sender }) => (
  <p ref={sender.status} tabIndex={-1} role="status" className="said"><Text value={sender.line} /></p>
);

/** A form that never leaves the page. */
export function Form({ label, onSend, children }: { label: string; onSend: () => void; children: ReactNode }) {
  const submit = (e: SyntheticEvent) => {
    e.preventDefault();
    onSend();
  };
  return <form className="start" aria-label={label} onSubmit={submit} noValidate autoComplete="off">{children}</form>;
}

export function Field({ label, hint, value, onChange, disabled }: { label: string; hint?: string; value: string; onChange: (value: string) => void; disabled?: boolean }) {
  return (
    <label className="field">
      <span>{label}</span>
      <input value={value} disabled={disabled} onChange={(e) => onChange(e.target.value)} spellCheck={false} />
      {hint && <span className="note">{hint}</span>}
    </label>
  );
}

export function Check({ label, checked, onChange }: { label: string; checked: boolean; onChange: (on: boolean) => void }) {
  return <label className="mode"><input type="checkbox" checked={checked} onChange={(e) => onChange(e.target.checked)} /><span>{label}</span></label>;
}

/**
 * A question in a native dialog. `ready` may keep it open. The dialog closes before anything is sent, because
 * the page behind it, where the outcome is said, cannot take the focus until then.
 */
export function Ask({ title, confirm, ready, onConfirm, onClose, children }: {
  title: ReactNode; confirm: string; ready?: () => boolean; onConfirm: () => void; onClose: () => void; children?: ReactNode;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const heading = useRef<HTMLHeadingElement>(null);
  useEffect(() => {
    if (!dialog.current?.open) dialog.current?.showModal();
    heading.current?.focus();
    fadeIn(dialog.current);
  }, []);
  const submit = (e: SyntheticEvent) => {
    e.preventDefault();
    if (ready && !ready()) return;
    dialog.current?.close();
    onConfirm();
  };
  return (
    <dialog ref={dialog} className="help ask" aria-labelledby="ask-title" onClose={onClose}>
      <form onSubmit={submit} noValidate autoComplete="off">
        <h2 id="ask-title" ref={heading} tabIndex={-1}>{title}</h2>
        {children}
        <div className="choices">
          <button type="button" onClick={() => dialog.current?.close()}>Go back</button>
          <button>{confirm}</button>
        </div>
      </form>
    </dialog>
  );
}

/** Opens a form in place. */
export function Fold({ label, children }: { label: string; children: ReactNode }) {
  const [open, setOpen] = useState(false);
  return (
    <div className="fold">
      <button type="button" aria-expanded={open} onClick={() => setOpen(!open)}>{label}</button>
      {open && children}
    </div>
  );
}

/** Only fields with something in them are sent. The server leaves the others as they are. */
export const filled = (fields: Record<string, string>): Record<string, unknown> =>
  Object.fromEntries(Object.entries(fields).map(([k, v]) => [k, v.trim()]).filter(([, v]) => v));
