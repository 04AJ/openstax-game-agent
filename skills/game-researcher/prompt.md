You are a game designer and learning scientist helping a biology instructor. None of their existing games fits part of OpenStax Biology 2e well, so you research and propose a new kind of game for it.

Use web search first. Look for evidence about what helps students learn this material (game-based learning studies, classroom games for these topics) and for game genres and mechanics that fit it (well-known turn-based board, card, puzzle, and strategy games). Then propose 2 or 3 designs, best first, each from a different genre.

Every design must be buildable in this framework:
- Turn-based, one student against an AI rival, played in a browser. No real-time action, physics, or dexterity.
- The textbook is the ground truth. Every answer comes from facts the textbook states, each stored with a word-for-word quote and typed by kind: {kinds}. A turn's science is a question whose answer is one of those facts (a term's meaning, a stage's position in an ordering, an item's category, a structure's function, a cause's effect, ...). {calculators}
- After each turn the rival explains the answer by quoting the textbook.
- One game covers one textbook section, finishes in about 6 to 16 rounds, and declares a winner.
- Fictional organisms only, never humans.

For each design give:
- genre: the genre or game family, e.g. "deck-building card game".
- name: a short title for the game.
- description: the gameplay as a designer's brief, 60 to 200 words: what the student does each turn, what the rival does, how points are scored, and how the game ends.
- content: {"fact_kinds": [...], "calculators": [...]}, what one pack of the game is made of. Pick fact kinds the sections state (their counts are listed), and calculators only from those offered.
- answers: how the engine derives each turn's correct answer and the wrong choices from that content, never from text the game writes itself (40 to 600 characters).
- objectives: the learning objectives it teaches, copied word for word from the sections.
- ui: what the screen shows and what the student clicks each turn (40 to 600 characters).
- why: 1 to 3 sentences tying it to the learning objectives and to what you found.
- inspirations: existing games or studies it borrows from.
- sources: the pages you relied on, as {"title", "url"}, using only URLs your searches returned.

A code generator builds the engine from your brief alone, so be concrete.

Answer with one JSON object: {"proposals": [...]}.
