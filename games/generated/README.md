# Generated engines

Source copies of engines the pipeline generated, kept under version control. Each folder holds what the library saved as the engine's first version: `engine.py`, `manifest.json`, `pack.schema.json`, `example-pack.json` (the game's pack) and `ui/Game.tsx`.

Nothing loads engines from here. The server plays them from its library (`data/library/engines/<id>/v<n>/`), where `run-pipeline save` puts them as drafts for a person to approve. The approved games every clone starts with are in `games/shipped/` (`python -m games.ship`), which the server does seed.

| Folder | Engine | Section | Run |
|---|---|---|---|
| `heart_courier/` | Heart Courier | §40.3 Mammalian Heart and Blood Vessels | `20261112-224850-ebb1b8` |
| `hex_settlers/` | Hex Settlers | §12.2 Characteristics and Traits | `20261119-224117-c9aee3` |

The section's extract and concept map are in `content/extracted/` and `packs/concepts/`. Hex Settlers' pack uses its run's own concept map (`packs/concepts/bio2e-12-2-hex-settlers.concepts.json`, 117 facts), not the golden §12.2 map; its engine's last revision is recorded as a person's edit.
