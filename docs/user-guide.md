# User guide for teachers

This app turns a section of the free OpenStax textbook *Biology 2e* into a short game. Students play against a computer rival, and every answer and explanation comes word for word from the textbook. You choose which games your students see, and a dashboard shows which topics the class finds hard.

You don't need to install anything. Someone technical sets up the server once (see the [README](../README.md)), and gives you its address, such as http://127.0.0.1:8000. Everything below happens in a web browser: use Chrome, Edge, Firefox, or Safari.

For the technical details behind each page, see the [developer documentation](developer-docs.md).

**Contents**

1. [What students see](#what-students-see)
2. [Your teacher pages](#your-teacher-pages)
3. [Make a new game](#make-a-new-game)
4. [Check a game and publish it](#check-a-game-and-publish-it)
5. [See how your class is doing](#see-how-your-class-is-doing)
6. [Change the rules](#change-the-rules)
7. [Questions](#questions)

## What students see

### Choosing a game

Students open the app's address. The start page, **Choose a game**, lists every game you have published. Each game covers one textbook section. They click **Play** on a game.

![The start page, listing every published game](images/user-guide/start-page.png)

The app comes with three games:

| Game | Textbook section | What students do |
|---|---|---|
| **Heart Courier** | §40.3, the heart and blood vessels | Steer a blood cell around the heart, lungs, and body by answering a question about each next stop. |
| **Helixle** | §14.3, DNA replication | Work out a hidden DNA strand in a few guesses, and predict what a replication experiment shows. |
| **Hex Settlers: Island Crosses** | §12.2, characteristics and traits | Breed animals to settle an island: fill in a Punnett square and predict the offspring. |

### Playing a game

![Heart Courier: the board on the left, the question on the right, and the buttons at the top](images/user-guide/play-heart-courier.png)

Every game has the same layout:

- **The top bar** shows the score against the rival, and the round.
- **The board** is in the middle. The question or task is beside it.
- **The buttons at the top right:**
  - **💬 Rival's explanations** opens the rival's explanations of each answer.
  - **❓ How to play** shows the instructions again.
  - **🏠 Home** goes back to the list of games.
  - **↻ New game** starts over.

The game is saved in the browser. A student who closes the tab and comes back carries on where they left off.

### Learning the rules

The first time a student plays a game, a few short cards explain the goal and the controls. They can click **Skip** and start straight away. Small 💡 tips also pop up the first time each move comes up.

![A "How to play" card](images/user-guide/how-to-play.png)

### Answering

Each game asks its questions in its own way. In Hex Settlers, for example, students pick two animals, fill in the Punnett square, and give the chance of the offspring they need.

![Hex Settlers: the Punnett square to fill in, beside the island board](images/user-guide/play-hex-settlers.png)

After a wrong answer, the game says so and shows the textbook's own words for that topic.

![Heart Courier after a wrong answer: the rival moves ahead, and the textbook passage appears above the next question](images/user-guide/wrong-answer.png)

### The rival explains every answer

After each answer, the rival explains the right answer and names the textbook passage it comes from. Students click **💬 Rival's explanations** to read them beside the game, and click a citation to read the passage itself.

![The rival's explanations open beside the board, with a textbook citation](images/user-guide/rival-explanations.png)

### Explaining their thinking

You can ask students to explain their answers: a claim, the evidence, and their reasoning. You can make this optional (students earn a bonus point), required, or turn it off. See [Change the rules](#change-the-rules).

![Hex Settlers asking the student to explain their cross](images/user-guide/explain-your-thinking.png)

## Your teacher pages

Open the app's address with `/instructor` at the end (for example http://127.0.0.1:8000/instructor), or click **Instructor** on the start page. The tabs across the top:

| Tab | Use it to |
|---|---|
| **Library** | See every game and its parts, play them, and publish drafts. |
| **Generate** | Make a new game from a textbook section. |
| **Runs** | Follow a game being made, then preview and publish it. |
| **Settings** | Change game length, points, and whether students must explain their answers. |
| **Pair** | Make another version of a game with different settings. |
| **Dashboard** | See which topics your class finds hard. |

**Student view**, at the top right, goes back to the start page.

![The Library tab: each game, its newest version, and whether it is approved](images/user-guide/library.png)

**Drafts and published games.** Every new game starts as a **draft**. Students can't see drafts; you can try them with **Preview**. A game appears on the students' start page only once you **approve** it. Nothing is ever overwritten: changing a game makes a new version, and students keep playing the approved one until you approve the new one.

## Make a new game

A game is made by Claude, an AI model, but Claude never writes the answers. It finds the facts in the textbook section (each one copied word for word), designs the game, and builds it. Automatic checks test everything against the textbook before you see it ([how Claude's work is checked](agents.md)). Making a game takes several minutes. On the server, it uses a paid Claude key.

There are two ways to make one. Use whichever your server is set up for.

### In the browser: the Generate page

This works when the server has a Claude key. Without one, the page says so.

![The Generate page: the section, the kind of game, and the settings and title](images/user-guide/generate-page.png)

1. **Choose a section.** Type its number, such as `12.2`, and click **Preview concepts**. The first time takes a few minutes. The page then lists the section's topics, with how many textbook facts each has.
2. **Choose the topics.** Untick any you don't want in the game.
3. **Choose the kind of game.** Pick **An existing engine** to reuse a kind of game you already have (such as Heart Courier) with this section's content. Or pick **A new kind of game**, give it a name, and describe how a turn works. Not sure? **💡 Suggest a game** proposes two or three designs to choose from.
4. **Give it a title**, the name students will see.
5. Click **Start the run**. The run's page opens and shows each step as it finishes.

### In Claude Code

If the server has no Claude key, someone with Claude Code can make the game from the project folder. They type a request such as:

> /game-pipeline Make a new fact-based game for section 40.3 called "Heart Courier"

![Starting a game in Claude Code](images/user-guide/claude-code-start.png)

Claude shows its plan and works through it, step by step.

![Claude Code's progress: each step of making the game](images/user-guide/claude-code-progress.png)

It stops to ask you at each choice. First, which topics to include:

![Claude Code asks which topics to include](images/user-guide/claude-code-concepts.png)

Later it shows you the game's screen, move by move, and asks whether to keep it or change it:

![Reviewing a new game's screen before it is saved](images/user-guide/screen-review.png)

When you approve the screen, it saves the game as a draft and gives you the link to its run:

![Claude Code saves the game and links to its run](images/user-guide/claude-code-saved.png)

## Check a game and publish it

Open the game's run: from the **Runs** tab, or from the link Claude Code gives you. The run page lists each step with a ✓ when its checks pass.

![A run page: every step checked](images/user-guide/run-stages.png)

At the bottom, the **Drafts** table lists what the run made.

![The Drafts table with Preview the game and Approve all](images/user-guide/approve-all.png)

1. **Click Preview the game and play it.** Students can't see it yet. While you preview, the **Start at** menu lets you jump to any level, so you can see every kind of question without playing through.

   ![Previewing a draft: the Start at menu jumps to any level](images/user-guide/preview-start-at.png)

2. **Fix anything you don't like (optional).** Click **Open** beside the pack to see the game's content as a tree: its levels and questions. Click one to change it. You never type an answer: answers are textbook facts you pick from a list, and the page checks every change. Then click **Save as … (draft)**, which makes a new draft version.

   ![Editing a game's content](images/user-guide/pack-editor.png)

3. **Click Approve all.** The game appears on the students' start page.

## See how your class is doing

The **Dashboard** tab shows how students do, one chapter at a time. It is anonymous: it shows the whole class, never individual students.

![The class dashboard for chapter 12](images/user-guide/dashboard.png)

- **Chapter:** pick the chapter to look at.
- **Reteach first** names the topics that most need another lesson.
- **Practice sessions** counts the games students started, and **Accuracy** is the share of right answers.
- **Topics** are listed from most to least in need, each with a status:
  - **Needs reteaching:** fewer than 40% of sessions mastered it.
  - **Developing:** 40% to 70%.
  - **Mastered:** 70% or more.
  - **Not enough data yet:** fewer than 3 sessions answered it.

  A topic counts as mastered in a session when its last three answers were right.
- **Details**, under a topic, shows the most common wrong answers (or how many tries students needed to get a calculation right), whether practice is helping, and the textbook passage the topic comes from.

Your own previews are left out, unless you tick **Options → Include instructor previews**.

## Change the rules

**Settings** holds *presets*: game length, points, and whether students must explain their answers.

![The Settings tab: a new preset with its rules and the explain-your-thinking choice](images/user-guide/settings.png)

1. Click **New preset** and give it a name, such as "Short game, explanations required".
2. Under **Rules**, click **Add a rule**, choose a rule (the box suggests each game's rules, such as `rounds` for its length) and type its value. Rules you leave out keep the game's own values.
3. Under **Claim, evidence, reasoning**, choose **Off**, **Optional** (students earn a bonus), or **Mandatory** (students must explain before their answer counts).
4. Click **Save preset**, then **Approve it**.

To use a preset, go to **Pair** and make another version of a game with it:

![The Pair tab: pick an engine, its pack, and a settings preset](images/user-guide/pair.png)

1. Pick the **Engine** (the kind of game), then its **Pack** (its content), then your **Settings** preset.
2. Give the new game a **Title**, and click **Create the game**.
3. Click **Preview it**, then **Approve** it when it's ready.

## Questions

| Question | Answer |
|---|---|
| A game isn't on the students' start page. | It, or one of its parts, is still a draft. Open its run from the **Library** and click **Approve all**. |
| The game's board is blank. | Open the game in Chrome, Edge, Firefox, or Safari. Some built-in browsers block games. |
| The Generate page says it can't use Claude. | The server has no Claude key. Ask whoever runs the server, or make the game in Claude Code. |
| Can I see what one student did? | No. The app doesn't record who played, so the dashboard shows the whole class. |
| Where do the answers come from? | Every answer is a fact quoted from the textbook, or a calculation (like a Punnett square) checked against the textbook. Claude writes the games, never the answers. |
| Something else went wrong. | The [developer documentation](developer-docs.md#troubleshooting) has a longer list. |
