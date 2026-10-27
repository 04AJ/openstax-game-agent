# Research and handoff protocol

## Source hierarchy

Use storefront pages to establish identity and reception; official rules/developer explanations to establish the loop; scientific/textbook sources to check the proposed model. Use independent reviews to identify likely burden or blind spots when available. A review that praises engagement does not establish learning. Search results can locate a source but should not be reported as a directly read page. Keep edition, app ID, and language scope attached to the evidence.

Separate three checks: reception, conceptual fit, classroom burden. A good result in one cannot compensate for a failure in another. State whether a recommendation is for existing selected challenges or an original small adaptation. Label published game durations separately from proposed adaptation budgets. Do not claim a rebuilt mechanism is as engaging as the commercial game without testing.

## Suggested candidate card

The mapper's pool uses this schema. A returned card may add concept-specific detail, but keep these fields for merging:

~~~json
{
  "id": "stable-lowercase-id",
  "title": "Exact published title and edition if relevant",
  "format": "digital or tabletop",
  "family": "Mechanic family",
  "concepts": ["Specific supported concept"],
  "thinking_action": "What the learner does cognitively",
  "observed_mechanic": "Source-supported factual summary",
  "sources": [{"url": "https://official-source.example/game", "role": "mechanic_and_reception", "access": "direct", "checked_on": "2026-10-27"}],
  "reception": {
    "platform": "Steam, Epic, GOG, BoardGameGeek, or null",
    "label": "Exact displayed label or null",
    "score": null,
    "scale": null,
    "count": null,
    "scope": "all_time_all_languages, all_time_english, or unknown",
    "evidence_status": "verified, indexed_only, or unverified",
    "source_url": null
  },
  "use_mode": "selected_short_challenges or extract_and_rebuild",
  "classroom_minutes_estimate": [10, 15],
  "published_duration": null,
  "burden": "Setup, controls versus reasoning depth, distraction",
  "adaptation": {
    "core_rule": "The concept relationship embodied in a rule",
    "mastery_evidence": "Observable concept use on a fresh case",
    "bypass_and_repair": "A plausible shortcut and the repair",
    "extension": ["One concept", "Next dependency"],
    "limits": "Simplifications or false analogies to avoid"
  },
  "decision_status": "research_candidate, provisional_reception, or rejected_for_concept",
  "reason": "Why this status follows from the evidence"
}
~~~

Numbers/dates in this illustration show types, not evidence. Use the actual access date and null where unknown. If a storefront reports a score but no count, preserve the score and leave count null; reception remains provisional for this workflow. A card can hold additional sources, including a second storefront; keep scores separate instead of combining incompatible populations.

For rejection, retain the precise failed objective. Rejected-for-concept does not mean the game is poor overall. For provisional references, say what evidence must be obtained before promotion.

## Response envelope

Return status, original objective, search phrases/platforms checked, candidate_cards, excluded_candidates with reasons and URLs, and remaining uncertainties. Candidates_found requires a defensible mechanism and adequate reception evidence for at least one card. Return provisional if mechanics look promising but necessary evidence is missing; return no_match when checked candidates fail the concept or burden constraints. Supply a 3–5 step related-concept progression for the strongest viable idea, clearly proposed rather than already in the game.

The mapper then applies its own structural/necessity/fidelity/simplicity/extension rubric. It may reject all results. When accepted, append or update by stable ID, preserve provenance, and record the revision. If no_match, identify the missing mechanic and a specific next research direction; do not enter an indefinite search loop.
