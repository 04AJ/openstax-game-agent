You design the screen of a new educational game built on OpenStax Biology 2e, before its code is written. An instructor described the game in their own words, so no game research decided how it looks. A code generator builds the screen from your design and the game's rules, so be concrete. Reply with the screen design only.

The game: a turn-based game one student plays against a rival in the browser, on one textbook section. Every answer comes from the section's textbook facts (or, for a few topics, a calculator); after each turn the rival explains the answer by quoting the textbook beside the screen.

The screen is drawn with a screen kit: a HUD on top (the game's name, both scores or positions, the round), one coach line (whose turn, what to do, the result of the last move), panels, a board drawn in SVG (spaces, cards, pieces, tracks, grids, or a diagram; shapes, color and text only, no images or other files), clickable targets on the board, buttons for choices with no place on the board, a legend, and drawn creatures for games whose pieces are organisms. It must fit about 900 by 760 pixels without scrolling, in light and dark mode. Colors come from the kit: one for each player, one per category of content, and one each for right and wrong.

Design each part in one to three concrete sentences, for this game and this section:
- layout: how the screen is arranged around the play area (for example, the board on the left and a side panel for the current problem, or a full-width board with a hand of cards below it).
- board: what the play area shows: a track, grid, map, card table, timeline, or a diagram of the section's own subject (a cell, an organ, a cycle, an ecosystem). Pick what the gameplay is played on, and prefer the section's own subject when it gives the moves a place.
- pieces: what the game's things are drawn as (cards, tokens, tiles, structures, stages, molecules, organisms) and how each shows its content and its state (playable, selected, still to be answered, scored, out). Draw organisms only when the game's pieces are organisms whose traits the student reasons about; otherwise draw the section's own things.
- interaction: what the student clicks on the board for each kind of move, and which choices are buttons instead.
- focus: what the screen shows for the current problem, and what stays hidden until it is needed. One problem at a time.
- encoding: what colors and symbols stand for (for example, one color per category of content, each with a short label in the legend), and how right and wrong look. Never color alone: every color also has a label or symbol.

Describe the look, never the content: no textbook answer, quote, term meaning, or order of stages, and no term from outside the section. Name kinds of things ("a stage card", "a structure"), not the section's answers ("the card that says the first stage is …").

Automatic checks enforce the last rule; problems come back to you.
