import { useEffect, useId, useLayoutEffect, useRef, useState, type KeyboardEvent, type ReactNode } from "react";
import { flushSync } from "react-dom";
import { api, getJson, post } from "../api";
import { Literal, ScopeState, Text } from "../components/marks";
import { Facts } from "../components/page";
import { list, MASK, plural, text, time } from "../format";
import { approveSettleMs, denySettleMs } from "../styles/tokens";
import { useAnnounce } from "./announce";
import { Press } from "./press";
import { aboutRisk, Risk, stepsToApprove, wordToType } from "./risk";
import { inScope, type ApprovalGroup, type Approvals, type Decision as Recorded, type Member } from "./types";

/** What the operator opened. Its membership is fixed at that moment and never grows. */
export interface Opened {
  n: number;
  group: ApprovalGroup;
  members: Member[];
  grouped: boolean;
  why?: string;
}
type Decision = "approved" | "denied";
export interface Decided {
  decision: Decision;
  type: string | undefined;
  members: Member[];
}
type Outcome =
  | { kind: "sending" | "done"; words: ReactNode }
  | { kind: "refused" | "missing"; words: ReactNode }
  | { kind: "unknown"; words: ReactNode; since: number; decision: Decision };

const print = (member: Member, group: ApprovalGroup) =>
  JSON.stringify([group.type, group.risk, member.target, member.scope, member.confidence, member.rationale, member.payload]);
export const waitingIds = (approvals: Approvals | undefined) =>
  new Map(list(approvals?.groups).flatMap((g) => list(g.members).map((m) => [m.intent_id, print(m, g)] as const)));

const Exact = ({ payload }: { payload: unknown }) =>
  payload === undefined || payload === null || payload === "" ? <p className="empty">Not supplied by the backend.</p>
    : <div className="exact"><Text mono value={typeof payload === "object" ? JSON.stringify(payload, null, 2) : payload} /></div>;

const recordedFor = async (taskId: string, ids: string[]) => {
  const { decisions } = await getJson<{ decisions?: Recorded[] }>(api.decisions(taskId), AbortSignal.timeout(5000));
  return list(decisions).filter((d) => ids.includes(d.intent_id));
};
const byWhom = (d: Recorded) => `${d.decision ?? "decided"}${d.decided_by ? ` by ${d.decided_by}` : ""}${d.decided_at ? `, ${time(d.decided_at)}` : ""}`;

export function Bay({ taskId, opened, approvals, asked, blocked, next, onOpenAgain, onOpenNext, onClose, onDecided, onSent }: {
  taskId: string;
  opened: Opened;
  approvals: Approvals | undefined;
  /** When the round that brought `approvals` was started. */
  asked: number;
  /** Why nothing can be decided now. */
  blocked: string | undefined;
  next: number;
  onOpenAgain: (ids: string[]) => void;
  onOpenNext: () => void;
  onClose: () => void;
  onDecided: (decided: Decided, from: HTMLElement | null) => void;
  onSent: () => void;
}) {
  const { group, members, grouped } = opened;
  const announce = useAnnounce();
  const id = useId();
  const [lost, setLost] = useState<ReadonlyMap<string, "gone" | "changed">>(new Map());
  const [left, setLeft] = useState<ReadonlySet<string>>(new Set());
  // Once Approve was taken away, only the operator brings it back (S17). "all" takes Deny away too.
  const [gate, setGate] = useState<"all" | "approve" | "review">();
  const [asking, setAsking] = useState<Decision>();
  const [typed, setTyped] = useState("");
  const [outcome, setOutcome] = useState<Outcome>();
  const [fate, setFate] = useState<string>();
  const [seen, setSeen] = useState<ReadonlySet<string>>(new Set());

  const heading = useRef<HTMLHeadingElement>(null);
  const decisionHeading = useRef<HTMLHeadingElement>(null);
  const sentence = useRef<HTMLParagraphElement>(null);
  const line = useRef<HTMLParagraphElement>(null);
  const status = useRef<HTMLParagraphElement>(null);
  const opener = useRef<HTMLButtonElement>(null);
  const denier = useRef<HTMLButtonElement>(null);
  const memberList = useRef<HTMLOListElement>(null);
  const inControls = useRef(false);

  // In a group, members that are not in scope are listed but never part of the decision. Alone, they can be denied.
  const locked = (m: Member) => grouped && !inScope(m);
  const waiting = members.filter((m) => !lost.has(m.intent_id));
  const remaining = waiting.filter((m) => !locked(m));
  const included = remaining.filter((m) => !left.has(m.intent_id));
  const scopeBlocked = !grouped && !inScope(members[0]!);
  const inside = members.filter(inScope).length;

  // The server's list is the truth. These corrections happen in the same render that brings the news.
  if (!outcome) {
    if (approvals) {
      const now = waitingIds(approvals);
      const news = waiting.filter((m) => now.get(m.intent_id) !== print(m, group));
      if (news.length) {
        setLost(new Map([...lost, ...news.map((m) => [m.intent_id, now.has(m.intent_id) ? "changed" : "gone"] as const)]));
        setAsking(undefined);
        if (grouped && gate !== "all") setGate("review");
      }
    }
    if (blocked && gate !== "all") {
      setGate("all");
      setAsking(undefined);
    } else if (scopeBlocked && !gate) {
      setGate("approve");
      if (asking === "approved") setAsking(undefined);
    }
  }

  useEffect(() => heading.current?.focus(), []);

  const lostCount = lost.size;
  useEffect(() => {
    if (!lostCount) return;
    announce(grouped ? `${lostCount} of this group no longer waiting. Nothing was approved. Review the rest to continue.`
      : "This request is no longer waiting. Nothing was approved here.", true);
  }, [lostCount, grouped, members.length, announce]);

  // If someone else decided the open request, say who and what (S15).
  const gone = !grouped && lost.get(members[0]!.intent_id) === "gone" ? members[0]!.intent_id : undefined;
  useEffect(() => {
    if (!gone) return;
    let here = true;
    recordedFor(taskId, [gone]).then(([d]) => here && d && setFate(`This request was already decided: ${byWhom(d)}.`), () => {});
    return () => void (here = false);
  }, [gone, taskId]);

  // If the control that had the focus was taken away, the focus goes to the line in its place, never to the body.
  useLayoutEffect(() => {
    if (inControls.current && document.activeElement === document.body && status.current) {
      status.current.focus();
      inControls.current = false;
    }
  });

  // A decision without an answer is looked up, after a round that started later. It is never sent again.
  const looking = useRef(false);
  useEffect(() => {
    if (outcome?.kind !== "unknown" || asked <= outcome.since || !approvals || looking.current) return;
    looking.current = true;
    const { decision } = outcome;
    const now = waitingIds(approvals);
    const ids = included.map((m) => m.intent_id);
    recordedFor(taskId, ids).then((found) => {
      const agreed = found.length === ids.length && found.every((d) => d.decision === decision);
      const words = agreed ? `Recorded after all: ${byWhom(found[0]!)}.`
        : found.length ? `The server recorded something else: ${byWhom(found[0]!)}${found.length < ids.length ? `, for ${found.length} of ${ids.length}` : ""}.`
          : ids.every((i) => now.has(i)) ? "Not received. Still waiting, and nothing was decided."
            : "No longer waiting, and no decision is on record. The server withdrew or replaced it.";
      setOutcome({ kind: agreed ? "done" : "missing", words });
      announce(words);
      if (agreed) onDecided({ decision, type: group.type, members: included }, line.current);
    }, () => {}).finally(() => void (looking.current = false));
  });

  useEffect(() => {
    if (!grouped || typeof IntersectionObserver === "undefined" || !memberList.current) return;
    const watch = new IntersectionObserver((entries) => {
      const shown = entries.filter((e) => e.isIntersecting).map((e) => (e.target as HTMLElement).dataset.id!);
      if (shown.length) setSeen((s) => new Set([...s, ...shown]));
    }, { threshold: 0.6 });
    for (const li of memberList.current.children) watch.observe(li);
    return () => watch.disconnect();
  }, [grouped]);

  const steps = stepsToApprove(group.risk, grouped, group.steps_to_approve);
  const first = members[0]!;
  const what = text(group.type) || "Action without a type";
  const on = grouped ? `these ${included.length}` : text(first.target) || "no single target";
  const word = wordToType(first);
  const sharedPayload = members.every((m) => JSON.stringify(m.payload) === JSON.stringify(first.payload));
  const sharedReason = members.every((m) => m.rationale === first.rationale);
  const hasMask = members.some((m) => text(m.payload).includes(MASK));
  const unseen = grouped && typeof IntersectionObserver !== "undefined" ? included.filter((m) => !seen.has(m.intent_id)).length : 0;

  const ask = (decision: Decision) => {
    if (decision === "approved" ? steps === 1 : !grouped) return void send(decision);
    flushSync(() => {
      setTyped("");
      setAsking(decision);
    });
    sentence.current?.focus();
    // All of it has to be seen, not only the sentence. At once, without motion.
    sentence.current?.parentElement?.scrollIntoView?.({ block: "nearest" });
  };
  const goBack = () => {
    const back = asking === "denied" ? denier : opener;
    flushSync(() => setAsking(undefined));
    back.current?.focus();
  };
  const resume = () => {
    flushSync(() => setGate(undefined));
    decisionHeading.current?.focus();
  };

  async function send(decision: Decision) {
    const about = <><Literal value={what} /> on {grouped ? plural(included.length, "target") : <Literal value={on} />}</>;
    const spoken = `${what} on ${grouped ? plural(included.length, "target") : on}`;
    flushSync(() => setOutcome({ kind: "sending", words: <>Sending your {decision === "approved" ? "approval" : "denial"} of {about}.</> }));
    line.current?.focus();
    const answer = await post(api.decide(taskId), { intent_ids: included.map((m) => m.intent_id), decision });
    const done = decision === "approved" ? "Approved" : "Denied";
    if (answer.kind === "accepted") {
      const n = Array.isArray(answer.body.decided) ? answer.body.decided.length : answer.body.decided;
      const partly = typeof n === "number" && n !== included.length ? ` The server recorded ${n} of ${included.length}.` : "";
      setOutcome({ kind: "done", words: <>{done}. {about}.{decision === "denied" && " It will not run."}{partly}</> });
      announce(`${done}. ${spoken}.${partly}`);
      onDecided({ decision, type: group.type, members: included }, line.current);
    } else if (answer.kind === "refused") {
      setOutcome({ kind: "refused", words: <>Refused: <Text value={answer.detail} />. Nothing was {decision}.</> });
      announce(`Refused: ${answer.detail}. Nothing was ${decision}.`);
    } else {
      setOutcome({ kind: "unknown", since: performance.now(), decision, words: "Not confirmed. We do not know if this arrived. Checking." });
      announce("Your decision is not confirmed.", true);
    }
    onSent();
  }

  const onKey = (e: KeyboardEvent) => {
    if (e.key !== "Escape" || e.nativeEvent.isComposing || !settled) return;
    e.stopPropagation();
    if (asking) goBack();
    else onClose();
  };
  const include = (member: string, on: boolean) => {
    const set = new Set(left);
    if (on) set.delete(member);
    else set.add(member);
    setLeft(set);
    if (asking) {
      setAsking(undefined);
      announce(`Confirmation closed. ${remaining.length - set.size} included.`);
    }
  };

  const none = !included.length && (remaining.length ? "No request is included." : grouped ? "None of these requests is still waiting." : lost.get(first.intent_id) === "changed"
    ? "The server changed this request. This version can no longer be approved." : (fate ?? "This request is no longer waiting. It was decided elsewhere, replaced or withdrawn. Nothing was approved here."));
  const ready = !blocked && !none;
  // While an answer is open, this stays on the page.
  const settled = outcome?.kind !== "sending" && outcome?.kind !== "unknown";

  return (
    <section className="bay" aria-labelledby={`${id}-title`} onKeyDown={onKey}>
      <h2 id={`${id}-title`} ref={heading} tabIndex={-1}>
        {grouped && `Group of ${members.length}: `}<Literal value={what} />{!grouped && <span className="sub">#<Literal value={first.intent_id} /></span>}
      </h2>
      {grouped && !outcome && <button type="button" className="plain" onClick={() => decisionHeading.current?.focus()}>Go to decision</button>}
      <Facts items={[
        ["Where", grouped ? `${plural(members.length, "target")}, listed below` : first.target ? <Literal value={first.target} /> : "No single target. This acts on the job."],
        ["Scope", grouped ? (inside === members.length ? "All in scope" : `${inside} of ${members.length} in scope`) : <ScopeWord scope={first.scope} />],
        ["Risk", <><Risk value={group.risk} full /><span className="sub">{aboutRisk(group.risk)}</span></>],
        ["Why", sharedReason ? first.rationale && <Text value={first.rationale} /> : "Differs, see each request"],
        ...(grouped ? [] : [["Confidence", first.confidence !== undefined && first.confidence !== null && <Text value={first.confidence} />] as [string, ReactNode]]),
        ["Effect", group.effect ? <Text value={group.effect} /> : "Not supplied by the backend"],
        ["If denied", "This action will not run. The job goes on with the others."],
      ]} />
      <h3>Exact action</h3>
      {sharedPayload ? <Exact payload={first.payload} /> : <p>Differs, see each request.</p>}
      {hasMask && <p className="note">Contains masked values. You cannot see them here.{grouped && " The server reports them as the same for all of these."}</p>}
      {opened.why && <p className="note">{opened.why}</p>}

      {grouped && (
        <>
          <h3>Requests</h3>
          <ol className="members" ref={memberList}>
            {members.map((m) => {
              const state = lost.get(m.intent_id);
              return (
                <li key={m.intent_id} data-id={m.intent_id}>
                  <label>
                    <input type="checkbox" checked={!state && !locked(m) && !left.has(m.intent_id)} disabled={!!state || !!outcome || locked(m)}
                      aria-label={`Include ${text(m.target)}, #${m.intent_id}`} onChange={(e) => include(m.intent_id, e.target.checked)} />
                    <Literal value={m.target} />
                  </label>
                  {state && <span className="sub">{state === "gone" ? "No longer waiting." : "Changed by the server."} Not in this group.</span>}
                  {!state && locked(m) && <span className="sub"><ScopeWord scope={m.scope} /> Cannot be approved and is not part of this decision. Open it under “Each request” to deny it.</span>}
                  {!state && left.has(m.intent_id) && <span className="sub">Left out. It stays in the queue.</span>}
                  {!sharedReason && <span className="sub">Why: <Text value={m.rationale || "not supplied"} /></span>}
                  {!sharedPayload && <Exact payload={m.payload} />}
                </li>
              );
            })}
          </ol>
        </>
      )}

      {outcome ? (
        <div className="controls">
          <p ref={line} tabIndex={-1} className="outcome">{outcome.words}</p>
          <div className="choices">
            {(outcome.kind === "refused" || outcome.kind === "missing") && (
              <button type="button" onClick={() => onOpenAgain(included.map((m) => m.intent_id))}>Open again</button>
            )}
            {settled && next > 0 && <button type="button" onClick={onOpenNext}>Open next ({next} waiting)</button>}
          </div>
        </div>
      ) : (
        <div className="controls" onFocus={() => void (inControls.current = true)} onBlur={(e) => e.relatedTarget && (inControls.current = false)}>
          <h3 ref={decisionHeading} tabIndex={-1}>{grouped ? `Decision on ${plural(included.length, "request")}` : "Decision"}</h3>
          <p className="note">An approval cannot be taken back here.</p>
          {blocked || none ? (
            <p ref={status} tabIndex={-1} className="outcome">{blocked ?? none}</p>
          ) : gate && gate !== "approve" ? (
            <div className="choices">
              <p ref={status} tabIndex={-1} className="outcome">{gate === "review" ? "This group has changed. Nothing was approved." : "Decisions were off for a while. Read the request again before you decide."}</p>
              <button type="button" onClick={resume}>{gate === "review" ? `Review the remaining ${remaining.length}` : "Continue with this request"}</button>
            </div>
          ) : (
            <div className="choices">
              <Press key={`deny-${gate}`} ref={denier} word="Deny" settleMs={denySettleMs} onPress={() => ask("denied")}>
                {grouped ? `Deny these ${included.length}` : <>Deny<span className="sr-only">, {what} on {on}</span></>}
              </Press>
              {gate === "approve" ? (
                <p className="outcome">Approving is not possible, because this target is not known to be in scope.</p>
              ) : (
                <Press key="approve" ref={opener} word="Approve" settleMs={approveSettleMs} onPress={() => ask("approved")}>
                  {grouped ? <>Continue to approve these {included.length}, risk {group.risk}</>
                    : <>{steps > 1 ? "Continue to approve" : "Approve"}<span className="sr-only">, {what} on {on}</span></>}
                </Press>
              )}
            </div>
          )}

          {asking && ready && (
            <div role="group" aria-labelledby={`${id}-ask`} className="confirm">
              <p id={`${id}-ask`} ref={sentence} tabIndex={-1}>
                <strong>{asking === "approved" ? "Approve" : "Deny"} <Literal value={what} /> on {grouped ? plural(included.length, "target") : <Literal value={on} />}?</strong>
              </p>
              {asking === "approved" && <p><Risk value={group.risk} full />{grouped && ", for all"}. Cannot be taken back here.</p>}
              {grouped && <p>{included.map((m, i) => <span key={m.intent_id}>{i > 0 && ", "}<Literal value={m.target} /></span>)}</p>}
              {unseen > 0 && <p>{unseen} of these have not been on screen.</p>}
              {asking === "approved" && steps === 3 && (
                <label className="type">
                  <span>Type <Literal value={word} /> to confirm</span>
                  <input value={typed} onChange={(e) => setTyped(e.target.value)} autoComplete="off" autoCapitalize="off" spellCheck={false} />
                </label>
              )}
              <div className="choices">
                <button type="button" onClick={goBack}>Go back</button>
                <Press key={asking} word="Confirm" settleMs={asking === "approved" ? approveSettleMs : denySettleMs} onPress={() => void send(asking)}
                  notYet={asking === "approved" && steps === 3 && typed.trim() !== word ? `Not sent. Type ${word} first.` : undefined}>
                  {asking === "approved" ? "Confirm approval" : "Confirm denial"}
                </Press>
              </div>
            </div>
          )}
        </div>
      )}
      {settled && <p className="close"><button type="button" className="plain" onClick={onClose}>Close</button></p>}
    </section>
  );
}

const ScopeWord = ({ scope }: { scope: string | undefined }) => (scope === "in_scope" ? <>In scope</> : <ScopeState scope={scope} checked={undefined} />);
