# Game SDK contract

Every generated game talks to the outside world only through `window.GameSDK`, loaded
from `/sdk/game-sdk.js`. The SDK is how a game gets answers, chance outcomes, book text,
and logging without doing any science itself.

> **Status:** this is the contract. The SDK file (`core/sdk/game-sdk.js`) and the server
> that backs it are not built yet. Games written against this contract pass
> `validate-pack`, but can't be played until both exist.

## Loading

```html
<script src="/sdk/game-sdk.js"></script>
<script src="game.js" defer></script>
```

```js
const sdk = await GameSDK.start();   // opens a session for this game; reads game.json from the page's folder
```

## Calls

All calls return Promises. Errors reject with an `Error` whose message is safe to show.

| Call | Returns | Use it for |
|---|---|---|
| `sdk.design()` | the game's design JSON | level ids, titles, tasks, `answer.examples`, retry feedback. Read these instead of hard-coding them |
| `sdk.level(id)` | one design level | the same, for one level |
| `sdk.run(adapter, inputs, {samples})` | `{result, samples?}` | the adapter's exact result, plus `samples` seeded draws from its `sample_field` (e.g. a litter of 4 genotypes). The only source of chance |
| `sdk.check(adapter, inputs, field, answer)` | `{correct, expected}` | grading a student's answer against `result[field]`, using the same comparison as validation (ratios in any order) |
| `sdk.diagnose(concept, inputs, field, answer)` | `{misconception, wrong_idea, correction, passages}` or `null` | whether a wrong answer matches a misconception's signature (same concept, same inputs, same `field`). A ratio answer such as `[["pink", 4]]` is compared with a probability-map signature such as `{"pink": "1"}` after the SDK reduces it to probabilities |
| `sdk.fact(id)` | `{id, claim, passage, quote}` | the answer key for fact questions. Show `quote` with the answer |
| `sdk.passage(id)` | `{id, text, heading_path, attribution}` | showing the book's own words next to feedback |
| `sdk.log(kind, data)` | `undefined` | recording evidence (below) |

## Events to log

| Kind | Data | When |
|---|---|---|
| `prediction` | `{level, concept, answer, correct, misconception}` | every committed answer, **before** any sample is shown |
| `explanation` | `{level, text, citations: [passage], claims: [{field, value}]}` | feedback shown to the student that states a result |
| `level_complete` | `{level, attempts}` | the level's mastery evidence was met |
| `reflection` | `{level, text}` | optional free text; never graded automatically |

## Rules

- **No `Math.random`, `crypto.getRandomValues`, `fetch`, `XMLHttpRequest`, `WebSocket`, `eval`, `new Function`, `import()` or external scripts.** `validate-pack` rejects them.
- **No answer computed in the game.** Every number comes from `sdk.run` or `sdk.check`, and every fact from `sdk.fact`.
- **Grade the prediction before sampling.** A lucky sample must never turn a wrong prediction into a success.
- **Cite.** Feedback that states a result names the passage it comes from, using `sdk.passage`.
