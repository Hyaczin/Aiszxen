# Aiszxen dashboard

Engagements, targets and scope rules (view and change), results (read and classify), evidence, past runs, a comparison of runs and the place of the report files (read only), and jobs: start, watch, decide, stop, with a console that shows what the run prints. Built from `BUILD-BRIEF.md` and `BUILD-BRIEF-PHASE-2.md` against `contract/`.

## Run it

```
npm ci                 # install scripts are off (.npmrc)
npm run dev            # sample data from contract/sample, with a "Sample data" notice, http://127.0.0.1:5173
npm run dev:live       # the real backend at http://127.0.0.1:8787, through a proxy. Here, Approve, Start and every form are real.
npm run build          # typecheck and production build into dist/
```

For the real backend, from the repository root: `python pentest.py dashboard`.
It can also serve the build itself: `python pentest.py dashboard --static dashboard/dist`.
The backend refuses requests from any other origin. `dev:live` works because its proxy passes on only its own page.

The app only calls `/api` on its own origin. The production build carries a same-origin content security policy
and contains no sample data.

## Check it

`npm run check` runs everything: build, contrast, size, tests, and a real-browser run.

| Script | What it checks |
|---|---|
| `check:contrast` | Every text and mark colour on every surface, both themes. No colour typed by hand. |
| `check:build` | Size limits, no samples, no outside addresses, policy, font licence |
| `test` | The accident test for approvals and Stop, all samples, emptied and missing sections, unknown values, no raw file names |
| `check:browser` | The production build in the installed Chrome or Edge: overflow, axe, keyboard, the live job at seven sizes, a graph of 300, every form at six sizes, the console, dialog, menu, theme. Screenshots in `.browser-check/` |

## Where things are

- `src/styles/tokens.css` and `tokens.ts` are generated from `../design/proposals/design-tokens.json` by `npm run tokens`.
- `src/live/` is the live job. `press.tsx` ignores accidental presses, `bay.tsx` decides, `risk.tsx` holds the rules for each risk level, `use-task.ts` polls.
- `src/live/console.tsx` switches between the log and the console. The console polls by itself and has nowhere to type, on purpose.
- `src/manage/` holds the forms for engagements, targets, scope and classifying results. `parts.tsx` sends a change once and says how it ended.
- `src/motion.ts` is the only use of the Motion library.
- `dev/sample-api.ts` answers `/api` in development. `dev/sample-live.ts` is a stand-in for the live endpoints and runs nothing, `dev/sample-manage.ts` is one for the forms. Nothing in `src/` imports them.
- The graph uses React Flow (`@xyflow/react`, MIT), loaded only when it opens. Its attribution link is hidden, because the app links to no outside site.
- `src/fonts/` holds IBM Plex Sans 450 and 600 (`@ibm/plex-sans` 2.0.0) and Plex Mono 400 (`@ibm/plex-mono` 2.5.0),
  Latin subset, unmodified. Licence: `public/licenses/IBM-Plex-OFL.txt`.

On Windows, open the folder with a capital drive letter (`D:`, not `d:`). Otherwise the tests fail with "failed to find the runner".
