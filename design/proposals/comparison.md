# Comparison

**Recommendation: Direction 01, Hold Line.**

All scores are the creative director's **judgement, not measurement**. Nothing has been built, tested with users or profiled. The same author wrote and scored the directions, so treat them as an argument to check, not as evidence.

## Scores

| Criterion | Max | 01 Hold Line | 02 Register | 03 Survey Sheet |
|---|---|---|---|---|
| Visual | 20 | 16 | 14 | 18 |
| Originality | 15 | 13 | 12 | 12 |
| UX | 20 | 18 | 14 | 12 |
| Motion | 10 | 9 | 6 | 8 |
| Brand fit | 10 | 9 | 8 | 7 |
| Feasibility | 10 | 7 | 9 | 4 |
| Performance | 10 | 8 | 10 | 5 |
| Accessibility | 5 | 4 | 5 | 2 |
| **Total** | **100** | **84** | **78** | **68** |

## Why

| Criterion | 01 Hold Line | 02 Register | 03 Survey Sheet |
|---|---|---|---|
| Visual | Restrained, with one strong structural mark | Beautiful for reading, plain while a job runs | The most striking single screen |
| Originality | The approval boundary is the layout. Panes around it are familiar. | A live, signed document is unusual for this kind of tool | Strong image, but map-first tools are a known genre |
| UX | Watching and deciding are visible together, in fixed places | Requests go off screen while reading | Two places for each request, and many tasks are not spatial |
| Motion | One move carries the product's meaning | Almost none, which is calm but loses the "it crossed" moment | Purposeful, but more than the 15% the brief asks for |
| Brand fit | Instrument, calm under load, human in control | Trustworthy and evidence-first, less of an instrument | Precise, but at risk of theatre |
| Feasibility | Phase 1 needs no graph. Standard parts. | Fewest parts | Own renderer, or a library pushed beyond its usual use |
| Performance | Graph and Motion load only with the live job | Lightest JS. Serif font size is the risk. | The heavy part is the product |
| Accessibility | Good base. Panes and map need care. | A document by construction | Needs a full parallel route |

## How the hard points compare

| Point | 01 | 02 | 03 |
|---|---|---|---|
| Accidental approval | Strongest: fixed bay that only the operator fills | Strong: one slip, appended entries | Strong: fixed slip, but pins add a second target |
| Seeing that something waits | Always visible | Sticky line only | Tray count and pins |
| Graph stability | Positions fixed, live growth | Perfect, but not live | Positions fixed, live growth, best at large sizes |
| Not checked vs. nothing found | Text, hatch and separate state | Text in an explicit line | The clearest image, plus text |
| Fit with a read-only phase 1 | Good. The Hold column shows past decisions. | Best | Poor |
| Reviewer | Good | Best | Weak |

## What would change the recommendation

- If most sessions are reading finished jobs rather than watching live ones, choose **02**.
- If jobs regularly reach thousands of items and position matters to decisions, prototype **03** again.

## Worth borrowing into 01

- From 02: stable numbers for decisions, and a changed request shown as a successor that refers to the old one. `pages.md` uses both on the Approval queue page.
- From 03: dashed outlines for items that were not checked. Used in the map and the outline.
