# Aiszxen dashboard

Read-only view of engagements, targets, results and evidence. Built from `BUILD-BRIEF.md` against `contract/`.

## Run it

```
npm ci                 # install scripts are off (.npmrc)
npm run dev            # sample data from contract/sample, with a "Sample data" notice, http://127.0.0.1:5173
npm run dev:live       # the real backend at http://127.0.0.1:8787, through a proxy
npm run build          # typecheck and production build into dist/
```

For the real backend, from the repository root: `python pentest.py dashboard`.
It can also serve the build itself: `python pentest.py dashboard --static dashboard/dist`.

The app only calls `/api` on its own origin. The production build carries a same-origin content security policy
and contains no sample data.

## Check it

`npm run check` runs everything: build, contrast, size, tests, and a real-browser run.

| Script | What it checks |
|---|---|
| `check:contrast` | Every text and mark colour on every surface, both themes. No colour typed by hand. |
| `check:build` | Size limits, no samples, no outside addresses, policy, font licence |
| `test` | Both samples, emptied and missing sections, unknown values, no raw file names |
| `check:browser` | The production build in the installed Chrome or Edge: overflow, axe, keyboard, dialog, menu, theme. Screenshots in `.browser-check/` |

## Where things are

- `src/styles/tokens.css` and `tokens.ts` are generated from `../design/proposals/design-tokens.json` by `npm run tokens`.
- `src/motion.ts` is the only use of the Motion library.
- `dev/sample-api.ts` answers `/api` in development. Nothing in `src/` imports it.
- `src/fonts/` holds IBM Plex Sans 450 and 600 (`@ibm/plex-sans` 2.0.0) and Plex Mono 400 (`@ibm/plex-mono` 2.5.0),
  Latin subset, unmodified. Licence: `public/licenses/IBM-Plex-OFL.txt`.
