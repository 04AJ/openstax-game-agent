# Game SDK contract

Every generated game talks to the outside world only through `window.GameSDK`, loaded
from `/sdk/game-sdk.js`. The SDK is how a game gets answers, chance, book text and
logging without doing any science itself.

> **Status:** this is the contract. The SDK file (`core/sdk/game-sdk.js`) and the server
> that backs it aren't built yet. Games written against this contract pass
> `validate-pack`, but can't be played until both exist.

## Words used here
- **Prediction:** the *student's* committed answer, made before they see any outcome. The game and the AI never predict anything.
- **Result:** the exact answer, computed by the concept's adapter (code checked against the book). Predictions are graded against it.
- **Sample:** random outcomes drawn from the result's distribution, such as a litter of 4 or a population of 10,000. Samples illustrate chance; they're never used for grading.

## Loading

```html
<script src="/sdk/game-sdk.js"></script>
<script src="vendor/chart.umd.js"></script>   <!-- optional third-party libraries, copied into vendor/ -->
<script src="game.js" defer></script>
```

```js
const sdk = await GameSDK.start();   // opens a session for this game; reads game.json from the page's folder
```

The same files work on both platforms. On `desktop`, the Electron wrapper (`core/desktop/`) serves them through a local server, and `window.desktop.saveFile(name, content)` is also available.

## Calls

Calls that reach the server return Promises; errors reject with an `Error` whose message is safe to show. `sdk.random.*` is synchronous.

| Call | Returns | Use it for |
|---|---|---|
| `sdk.design()` | the game's design JSON | level ids, titles, tasks, `answer.examples`, retry feedback. Read these instead of hard-coding them |
| `sdk.level(id)` | one design level | the same, for one level |
| `sdk.run(adapter, inputs, {samples})` | `{result, samples?}` | the adapter's exact result, plus `samples` seeded draws from its `sample_field`. There's no limit on `samples`: 4 for a litter, 10,000 to show a sample converging on the expected ratio |
| `sdk.check(adapter, inputs, field, answer)` | `{correct, expected}` | grading a prediction against `result[field]`, using the same comparison as validation (ratios in any order, plus the textbook check's tolerance if it has one) |
| `sdk.random.next(stream)` | a number in [0, 1) | chance in **game mechanics**: events, turn order, card draws. Not for science outcomes |
| `sdk.random.int(stream, min, max)` | an integer, inclusive | the same |
| `sdk.random.pick(stream, array)` | one element | the same |
| `sdk.random.shuffle(stream, array)` | a shuffled copy | the same |
| `sdk.fact(id)` | `{id, claim, passage, quote}` | the answer key for fact questions. Show `quote` with the answer |
| `sdk.passage(id)` | `{id, text, heading_path, attribution}` | showing the book's own words next to feedback |
| `sdk.log(kind, data)` | `undefined` | recording evidence (below) |

`sdk.random` streams are seeded from the session and named (for example `"deck"` or `"weather"`). Every draw is logged, so a play session can be replayed exactly.

## Events to log

| Kind | Data | When |
|---|---|---|
| `prediction` | `{level, concept, answer, correct}` | every committed answer, **before** any sample is shown |
| `explanation` | `{level, text, citations: [passage], claims: [{field, value}]}` | feedback shown to the student that states a result |
| `level_complete` | `{level, attempts}` | the level's mastery evidence was met |
| `reflection` | `{level, text}` | optional free text; never graded automatically |

## Rules

- **Chance comes only from the SDK.** Use `sdk.run` samples for science outcomes and `sdk.random.*` for game mechanics. `validate-pack` rejects any other random call in the game's own code: `Math.random`, `crypto.getRandomValues`, and a library's own random helpers.
- **No answer computed in the game.** Every number comes from `sdk.run` or `sdk.check`, and every fact from `sdk.fact`.
- **Libraries are welcome.** Game engines, charting and UI libraries go in `vendor/`, copied in rather than loaded from the internet, so the game also works offline. Use them for drawing and interaction, not for chance or networking.
- **No direct networking or dynamic code:** no `fetch`, `XMLHttpRequest`, `WebSocket`, `eval`, `new Function` or `import()` in the game's own code.
- **Grade the prediction before sampling.** A lucky sample must never turn a wrong prediction into a success.
- **Cite.** Feedback that states a result names the passage it comes from, using `sdk.passage`.
