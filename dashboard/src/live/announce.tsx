import { createContext, useCallback, useContext, useState, type ReactNode } from "react";

type Announce = (message: string, urgent?: boolean) => void;
const Context = createContext<Announce>(() => {});
export const useAnnounce = () => useContext(Context);

/** The two live regions of the live page (direction-01.md 8.7). They are always in the page. */
export function Announcer({ children }: { children: ReactNode }) {
  const [said, setSaid] = useState({ polite: "", urgent: "" });
  const announce = useCallback<Announce>((message, urgent) => {
    const region = urgent ? "urgent" : "polite";
    // A repeated message is only read again if the text differs.
    setSaid((s) => ({ ...s, [region]: s[region] === message ? `${message} ` : message }));
  }, []);
  return (
    <Context.Provider value={announce}>
      {children}
      <p className="sr-only" role="status">{said.polite}</p>
      <p className="sr-only" role="alert">{said.urgent}</p>
    </Context.Provider>
  );
}
