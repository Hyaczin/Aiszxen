import { useEffect, useRef, useState, type KeyboardEvent, type ReactNode, type Ref } from "react";
import { useAnnounce } from "./announce";

interface Props {
  children: ReactNode;
  /** The visible word, for messages. */
  word: string;
  settleMs: number;
  onPress: () => void;
  /** A reason not to act yet. It is said when pressed. */
  notYet?: string;
  ref?: Ref<HTMLButtonElement>;
}

/**
 * A button that decides something. It ignores presses that were already on their way when it appeared
 * (direction-01.md S4, S5): for the settle time, and any press that began before its end. A click without a
 * press, as a screen reader sends it, counts once the time is over. The timer never shows or brings back a control.
 */
export function Press({ children, word, settleMs, onPress, notYet, ref }: Props) {
  const announce = useAnnounce();
  const [ready, setReady] = useState(false);
  const readyAt = useRef(Infinity);
  const began = useRef<number | null>(null);
  const early = useRef(false);

  useEffect(() => {
    let timer: ReturnType<typeof setTimeout>;
    const settle = () => {
      clearTimeout(timer);
      readyAt.current = performance.now() + settleMs;
      setReady(false);
      timer = setTimeout(() => {
        setReady(true);
        if (early.current) announce(`${word} is available.`);
        early.current = false;
      }, settleMs);
    };
    settle();
    // The click that brings the window back must not decide anything.
    window.addEventListener("focus", settle);
    return () => {
      clearTimeout(timer);
      window.removeEventListener("focus", settle);
    };
  }, [settleMs, word, announce]);

  const start = () => void (began.current = performance.now());
  const forget = () => void (began.current = null);
  const key = (e: KeyboardEvent) => {
    if (e.key !== "Enter" && e.key !== " ") return;
    if (e.repeat) e.preventDefault();
    else start();
  };
  const click = () => {
    const from = began.current ?? performance.now();
    forget();
    if (from < readyAt.current) {
      early.current = true;
      return announce(`Not sent. ${word} is available in a moment.`);
    }
    if (notYet) return announce(notYet);
    onPress();
  };
  return (
    <button type="button" className="decide" aria-disabled={!ready || !!notYet} onPointerDown={start} onPointerLeave={forget}
      onPointerCancel={forget} onBlur={forget} onKeyDown={key} onClick={click}
      ref={ref}>
      {children}
    </button>
  );
}
