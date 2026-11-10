"""The Docker files stay in step with the repo: pinned base images, nothing local in the build
context, the paths the image copies exist, and the server is reachable from outside it."""

import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
DOCKERFILE = (REPO / "Dockerfile").read_text(encoding="utf-8")
IGNORED = {line.strip() for line in (REPO / ".dockerignore").read_text(encoding="utf-8").splitlines() if line.strip() and not line.startswith("#")}
COMPOSE = (REPO / "docker-compose.yml").read_text(encoding="utf-8")


def test_base_images_are_pinned_to_exact_versions():
    images = re.findall(r"^FROM (\S+)", DOCKERFILE, re.MULTILINE)
    assert images
    for image in images:
        assert re.search(r":\d+\.\d+\.\d+-", image), f"{image} is not pinned to an exact version"


def test_local_state_and_secrets_stay_out_of_the_build_context():
    gitignored = {line.strip() for line in (REPO / ".gitignore").read_text(encoding="utf-8").splitlines() if line.strip() and not line.startswith("#")}
    covered = {p.replace("**/", "") for p in IGNORED}
    assert gitignored <= covered, f".dockerignore misses: {sorted(gitignored - covered)}"
    assert {".git/", ".env"} <= IGNORED


def test_copied_paths_exist_and_are_not_ignored():
    for source in re.findall(r"^COPY (?!--from)(?:--\S+ )*(.+) \S+$", DOCKERFILE, re.MULTILINE):
        for path in source.split():
            if path != ".":
                assert (REPO / path).exists(), f"the Dockerfile copies {path}, which doesn't exist"
                assert path.rstrip("/") + "/" not in IGNORED and path not in IGNORED, f"{path} is in .dockerignore"
    for needed in ("content/", "packs/", "skills/", "web/engine-host/"):
        assert needed not in IGNORED, f"the server needs {needed} at run time"


def test_the_server_listens_beyond_localhost_and_keeps_its_data():
    assert '"--host", "0.0.0.0"' in DOCKERFILE
    assert 'VOLUME ["/app/data"]' in DOCKERFILE and "WORKDIR /app\n" in DOCKERFILE  # core.config's default data folder
    assert "FOUNDERS_" not in DOCKERFILE
    assert ":/app/data" in COMPOSE
    assert "USER app" in DOCKERFILE, "the server should not run as root"
