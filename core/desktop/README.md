# Desktop wrapper

`main.cjs`, `preload.cjs` and `package.json` turn a generated game into an Electron desktop app. A game whose design chooses `"platform": "desktop"` gets an **unchanged** copy of these three files in `games/<id>/desktop/`, and `validate-pack` checks the copy byte for byte. Edit them here, never in a game.

The game files are the same as for the web platform. The wrapper starts the pipeline's local server, which serves the game and backs the game SDK, then opens a window on it. Textbook links open in the student's own browser, and the page can save a file only through `window.desktop.saveFile(name, content)`.

```bash
cd games/<id>/desktop
npm install
npm start          # GAME_PYTHON and GAME_PORT override the Python command and port (default 8765)
```

**Status:** the server (`server.main:app`) isn't built yet, so the wrapper can't run a game until it is. It also runs from a checkout of this repo. Packaging it with its own Python for students to download is a later step.
