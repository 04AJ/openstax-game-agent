# Worked rejection: Osmos is not an osmosis lesson

This desk check exercises both skills' ability to reject a misleading match.

## Keep the objective fixed

Objective: predict the direction of net water movement across a selectively permeable membrane when the two compartments differ in nonpenetrating solute concentration. State simplified equal initial pressure/temperature conditions. A valid extension can address tonicity and cell-volume change; it must not imply all solutes are nonpenetrating or that pressure never matters. The reference concept is described in [OpenStax 5.2, Passive Transport](https://openstax.org/books/biology-2e/pages/5-2-passive-transport).

The existing pool has routes, queues, resource conversions, and trait constraints, but no verified mechanic that combines membrane permeability, compartment concentrations and net water movement. Relabeling passengers as water cannot supply those missing relationships. The matcher should return needs_scout for this objective.

## What the fallback research found

Searching the similarly named Osmos produced a trustworthy [Steam page](https://store.steampowered.com/app/29180/Osmos/). It displayed Very Positive, 86% positive from 697 all-time reviews. The observed loop is growing by absorbing other motes and moving by ejecting matter. Neither the title nor favorable reception establishes selective permeability or osmotic movement.

The concept-fit scores are structural 0, necessity 0, fidelity 0, simplicity 1, extension 0. This is a decisive rejection for osmosis despite acceptable reception. It does not imply the game is poor, or that absorption/momentum mechanics have no other educational use.

The relevant platform searches in this run did not establish a short, well-rated game with a verified osmosis mechanic. This is a bounded no_match result, not a claim that no such game exists. Do not broaden osmosis into generic movement or cell biology merely to return a title.

## Useful return packet

~~~json
{
  "status": "no_match",
  "original_objective": "Predict net water movement through a selectively permeable membrane under stated compartment conditions.",
  "candidate_cards": [],
  "excluded_candidates": [
    {"id": "osmos", "reason": "Verified absorption/ejection loop lacks selective permeability and compartment water movement.", "url": "https://store.steampowered.com/app/29180/Osmos/"}
  ],
  "missing_mechanic": "Two compartments, an explicit permeability rule, water movement in both directions, and a concentration-dependent net change.",
  "next_research_direction": "Look for membrane-transport challenge activities from science education publishers or universities, then verify both rules and independent reception; label unrated simulations separately."
}
~~~

## A new design is a separate option

If an original activity is wanted, a small two-compartment water-token simulation is plausible: predict direction before observing bidirectional movement; compare an impermeant versus permeant solute; then predict cell-volume effects under stated assumptions. Score the prediction/model, not a lucky trajectory. The scientific model must be validated before coding, especially when pressure or changing volume is introduced.

That is an original proposed design, not a discovered game or a sourced claim about Osmos. It should not be silently promoted into the researched pool as a verified commercial mechanic.

Iteration change: retained Osmos as a negative-evidence card and added explicit relationship/false-analogy checks to both skills. The scout can return no_match without forcing an unsuitable match.
