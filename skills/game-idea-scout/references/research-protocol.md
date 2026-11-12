# Research and handoff protocol

Use storefronts for identity and player reception. Use official rules, developer explanations, and educator materials for the original purpose, mechanics, and representative gameplay. Check the proposed scientific or technical model against subject sources. Keep dates, platform, score scale, count, population, and language scope with the evidence. If a source is available only as an indexed excerpt, label that access. Record unavailable fields as unknown.

Evaluate reception, conceptual fit, and classroom burden independently. A short selected challenge can use the original game. An adaptation extracts a small mechanic and redesigns the task. Label estimated activity duration and published full-game duration.

## Catalog entry

Match the mapper's compact JSON index. Paths are relative to the index in the mapper's references folder. The same ID and path link the title from the Markdown catalog.

~~~json
{
  "id": "stable-title-id",
  "title": "Published title and edition",
  "format": "digital",
  "family": "Mechanic family",
  "original_focus": "The developer's subject area and target concepts",
  "original_purpose": "Explicit instructional focus or another sourced purpose",
  "concepts": ["Candidate concepts for adaptation"],
  "thinking_action": "What the learner needs to do",
  "use_mode": "selected_short_challenges",
  "decision_status": "research_candidate",
  "detail_path": "games/stable-title-id.md",
  "added_on": "YYYY-MM-DD"
}
~~~

Format is digital or tabletop. Use selected_short_challenges for a compact part of the original or extract_and_rebuild for a proposed adaptation. Use research_candidate when reception is adequate, provisional_reception when evidence is sparse, or rejected_for_concept for a documented mismatch to a specific objective.

## Detail page

Write a Markdown page with a link back to the catalog. Include these sections when the evidence is available.

| Section | Include |
| --- | --- |
| Original focus and purpose | Published subject and learning goals. Identify any subject alignment inferred from the game rules. |
| Game visual | Official screenshot or tabletop setup photo with alt text, credit, direct image URL, and source page. Identify promotional artwork or an annotated preview accurately. Provide an official gallery link if embedding or retrieval fails. |
| How the original plays | Core loop, player goal, feedback, and a concrete representative decision. Label illustrative situations and verify any exact level name or rules claim. |
| Design notes for teaching | A reusable interaction, a short example of the proposed adaptation, a progression of related concepts, and evidence to check on a fresh case. Explain what learners can infer from the feedback and what shortcuts can bypass that inference. |
| Setup and limits | Expected prerequisites, proposed activity duration, original duration if published, and where the model or analogy breaks down. |
| Sources and reception | Source URLs, dates, access scope, score and scale, rating count and population. Keep reception from different stores distinct. |

Prefer an image that shows the decision or the feedback. Record image and source links together so future runs can verify or replace the image. The host can embed the verified remote URL when supported. Do not fabricate media or download it to bypass a display restriction.

## Response envelope

Return status, original objective or expansion brief, search terms and platforms, candidate entries with complete detail pages, exclusions with reasons and URLs, and unresolved evidence gaps. Use candidates_found for a supported candidate, provisional for promising leads with missing evidence, or no_match when no candidate fits the objective and burden limits. When maintaining the library, preserve earlier source evidence and update both indexes and the detail page together. The mapper checks fit again for the specific learning objective.
