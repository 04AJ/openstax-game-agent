---
name: game-idea-scout
description: Research simple games when concept-game-mapper reports no suitable match or when expanding an educational game catalog. Verify original focus and mechanics, collect source-backed visuals and gameplay examples, and return linked detail pages with teaching design notes.
---

# Game Idea Scout

Find a missing reasoning mechanic, not just another game with the topic in its title. Prefer short, legible decisions where applying the target concept controls the outcome.

## Input and scope

Read the mapper's needs_scout packet for the objective, concept model and limits, audience, constraints, rejected ideas, and missing thinking action. For direct catalog expansion, inspect the current index and look for missing concepts or mechanics within the requested scope. Honor the requested count and preserve the original objectives.

This skill is a fallback, not a mandatory web search after every successful pool match. It can be run by the same AI. Consult [the research and handoff protocol](references/research-protocol.md) for evidence fields and the output contract.

## Search for the operation

Translate the objective into verbs and constraints: distinguish competing hypotheses, preserve a conserved quantity, trace a dependency, combine independent chances, or predict a threshold. Search those mechanics as well as subject terms. Check Steam, Epic Games Store, GOG, and official developer sources for digital games; use publisher rules and BoardGameGeek or a substantial independent review for tabletop games. Educational institutions can establish scientific credibility, but that does not supply a player rating.

For a focused gap, start with a short list of leads. For an explicit catalog expansion, screen enough leads to reach the requested number of suitable additions. If promising leads run out, report the shortfall or provisional evidence with the reason.

## Verify quality and suitability separately

Verify title, edition/app identifier, core loop, setup burden, prerequisite skills, and why it is interesting. Record exact source URLs, access date, rating scale, score, count, language scope, and all-time versus recent scope when shown. Use null for unavailable fields. Distinguish a directly read page from an indexed excerpt. A blocked page does not verify its current contents. Do not confuse ESRB/PEGI age classifications with player reviews or similarly named games with each other.

As adjustable screening defaults, favor Steam reception of at least 80% positive with at least 100 reviews in the recorded scope; for a five-star storefront favor at least 4/5 and record the sample size; for BoardGameGeek favor at least 7/10 with at least 100 ratings. Missing sample size or missing independent reception makes the reception check provisional. Do not convert scores between platforms or accept a publisher's claim of popularity as independent reception. A smaller but well-documented niche game can be retained as provisional with the exception explained, not quietly called highly rated.

High reception supports interest, not educational effectiveness. Check instructional fit independently. Read rules or an official gameplay explanation; inspect independent criticism for onboarding, obscure rules, grinding, long setup, or difficult later content when accessible. If gameplay has not been tried, say so. Do not invent playtime: distinguish published full-game duration from an estimated classroom adaptation.

## Collect evidence for the detail page

- Record the original focus and purpose from developer materials, official rules, or educator guides. Identify an inferred alignment as such when the source describes a general puzzle. For example, Turing Complete explicitly focuses on digital logic and CPU architecture.
- Look for an official gameplay screenshot, press-kit image, or tabletop setup photo that shows the actual interaction. Record its image URL, gallery or source page, creator or publisher credit, and descriptive alt text. Check that the URL resolves. If a verified image is unavailable or the host cannot embed it, link the official gallery and identify the limitation.
- Describe a representative player decision, what changes, and how the game responds. Cite exact levels or turns only when verified. Identify an invented exercise as illustrative. Extract design points such as visible state, bounded choices, and feedback, then explain how they support the proposed concept.

## Extract the smallest faithful mechanic

Map the concept to objects, causal rules, player choices, and visible feedback. Explain why the learner's reasoning matters and how a misconception changes the result. Keep the core interaction recognizable while removing unrelated management, optimization, speed, combat, and narrative dependencies. If removing them also removes the interesting or meaningful interaction, reject the candidate.

Suggest a short progression with one new related concept per step and a fresh-case check. Do not import a whole campaign or claim that optional science explanations make the concept necessary. State model limits: simulated chemistry, biology-themed resource economies, and visual resemblance are not automatically scientific models. Scientific errors and a path that bypasses the concept are vetoes regardless of reception.

## Return, then re-evaluate

Return status candidates_found, provisional, or no_match; source-backed cards; exclusions and reasons; and the original objective. Candidates_found requires at least one candidate with adequate reception evidence and a defensible concept mechanism. A candidate can qualify only as inspiration for an adaptation; make that limitation explicit. The mapper must still apply its fit rubric and bypass audit before selecting it.

Use the [catalog and detail-page contract](references/research-protocol.md) for each candidate. Return a compact catalog entry plus the complete Markdown detail page. When the user asks to expand the library, add the detail page and link it from both the human catalog and JSON index. Deduplicate by stable ID and exact edition. Preserve existing evidence and the original objective. If the host lacks filesystem access, return the same entry and page in text.

Save what was searched, what failed, what changed, and the next useful research direction. A no_match result is useful: it prevents a false analogy from entering future designs.
