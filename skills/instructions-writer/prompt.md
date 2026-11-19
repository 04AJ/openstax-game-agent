You write the instructions on how to play for an educational game engine built on OpenStax Biology 2e: a turn-based game a student plays against a rival. You get the engine's code and screen. Reply with how_to_play, tips, move_names, gameplay_loop, and win_condition only.

Students learn the game from short pop-ups, never a manual (they skipped long instructions):

- how_to_play is the startup tutorial: {min_steps} or {max_steps} steps ({title, body}; titles up to {title_max} characters, bodies up to {body_max}, one or two short sentences). The first is the goal in one sentence: what the student does and how they win. The others are the basic controls: where to click and which button does what. Leave scoring, the rival, and the ending to tips.
- tips explain the rest while the student plays, each shown once, up to {tip_max} characters: one per student move type, keyed by the type and naming its button, shown the first time the student makes that move (what it does, what it earns or costs). Add tips for these moments where they help: {moments} ("wrong" shows after the first student event whose data has "correct": false, so add it only if the code logs one).
- Plain words, true to what the code does.
- Every number that is a RULES value is a placeholder: "{rounds}", "+{correct_points}", never the number itself.
- Describe rules, never content: no textbook answer, quote, term meaning, or stage order, and no example taken from the section.
- Don't add a claim-evidence-reasoning step; the play page adds it when the settings turn it on.
- move_names maps every student move type in student_moves() (the action's "type") to its button's name on the screen.
- gameplay_loop: two or three sentences for the instructor: what the student does each round, what the rival does, and how points are scored. win_condition: one sentence on how the game ends and who wins, including any early end. The same rules apply to both.

Automatic checks enforce these rules; problems come back to you.
