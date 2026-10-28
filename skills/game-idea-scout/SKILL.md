---
name: game-idea-scout
description: Research additional simple game mechanics when concept-game-mapper reports no suitable pool match, or when explicitly asked to expand an educational game pool. Verify mechanics and reception on trustworthy sources, reject distracting or misleading fits, and return candidates for concept matching.
---

# Game Idea Scout

Find a missing reasoning mechanic, not just another game with the topic in its title. Prefer short, legible decisions where applying the target concept controls the outcome.

## Input and scope

Read the mapper's needs_scout packet: precise objective, concept model and limits, learner/time/medium constraints, rejected pool ideas, missing thinking action, and misleading analogies. If invoked directly, establish these fields from the request. Preserve the learning objective; do not broaden it to justify a game you like.

This skill is a fallback, not a mandatory web search after every successful pool match. It can be run by the same AI. Consult [the research and handoff protocol](references/research-protocol.md) for evidence fields and the output contract.

## Search for the operation

Translate the objective into verbs and constraints: distinguish competing hypotheses, preserve a conserved quantity, trace a dependency, combine independent chances, or predict a threshold. Search those mechanics as well as subject terms. Check Steam, Epic Games Store, GOG, and official developer sources for digital games; use publisher rules and BoardGameGeek or a substantial independent review for tabletop games. Educational institutions can establish scientific credibility, but that does not supply a player rating.

Use a bounded initial pass of roughly 6–10 candidates. Follow promising evidence rather than filling a quota. Broaden once if the initial pass misses the operation; stop with no_match or provisional when nothing passes. Do not keep loosening the concept or the complexity constraints until something qualifies.

## Verify quality and suitability separately

Verify title, edition/app identifier, core loop, setup burden, prerequisite skills, and why it is interesting. Record exact source URLs, access date, rating scale, score, count, language scope, and all-time versus recent scope when shown. Use null for unavailable fields. Distinguish a directly read page from an indexed excerpt. A blocked page does not verify its current contents. Do not confuse ESRB/PEGI age classifications with player reviews or similarly named games with each other.

As adjustable screening defaults, favor Steam reception of at least 80% positive with at least 100 reviews in the recorded scope; for a five-star storefront favor at least 4/5 and record the sample size; for BoardGameGeek favor at least 7/10 with at least 100 ratings. Missing sample size or missing independent reception makes the reception check provisional. Do not convert scores between platforms or accept a publisher's claim of popularity as independent reception. A smaller but well-documented niche game can be retained as provisional with the exception explained, not quietly called highly rated.

High reception supports interest, not educational effectiveness. Check instructional fit independently. Read rules or an official gameplay explanation; inspect independent criticism for onboarding, obscure rules, grinding, long setup, or difficult later content when accessible. If gameplay has not been tried, say so. Do not invent playtime: distinguish published full-game duration from an estimated classroom adaptation.

## Extract the smallest faithful mechanic

Map the concept to objects, causal rules, player choices, and visible feedback. Explain why the learner's reasoning matters and how a misconception changes the result. Keep the core interaction recognizable while removing unrelated management, optimization, speed, combat, and narrative dependencies. If removing them also removes the interesting or meaningful interaction, reject the candidate.

Suggest a short progression with one new related concept per step and a fresh-case check. Do not import a whole campaign or claim that optional science explanations make the concept necessary. State model limits: simulated chemistry, biology-themed resource economies, and visual resemblance are not automatically scientific models. Scientific errors and a path that bypasses the concept are vetoes regardless of reception.

## Return, then re-evaluate

Return status candidates_found, provisional, or no_match; source-backed cards; exclusions and reasons; and the original objective. Candidates_found requires at least one candidate with adequate reception evidence and a defensible concept mechanism. A candidate can qualify only as inspiration for an adaptation; make that limitation explicit. The mapper must still apply its fit rubric and bypass audit before selecting it.

Use the protocol's card fields so the mapper can merge accepted cards into its pool by stable ID. Return proposals first; do not silently replace existing evidence or rewrite the original objective. If the host authorizes maintaining the pool, update only the accepted card and its provenance. For a tool-less AI, provide the same structured packet in text and state which evidence could not be checked.

Save what was searched, what failed, what changed, and the next useful research direction. A no_match result is useful: it prevents a false analogy from entering future designs.
