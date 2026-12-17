"""Use an isolated Homebrew checkout so no package enters the normal Cellar."""

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def exercise(work):
    source = Path(subprocess.check_output(["brew", "--repository"], text=True).strip())
    python = (
        Path(
            subprocess.check_output(
                ["brew", "--prefix", "python@3.12"], text=True
            ).strip()
        )
        / "bin/python3.12"
    )
    home, prefix, packages = work / "home", work / "brew", work / "pkgs"
    home.mkdir()
    env = {
        "HOME": str(home),
        "PATH": "/usr/bin:/bin:/usr/sbin:/sbin",
        "LANG": "en_US.UTF-8",
        "HOMEBREW_NO_ANALYTICS": "1",
        "HOMEBREW_NO_AUTO_UPDATE": "1",
        "HOMEBREW_NO_INSTALL_CLEANUP": "1",
        "HOMEBREW_NO_ENV_HINTS": "1",
        "HOMEBREW_NO_INSTALLED_DEPENDENTS_CHECK": "1",
        "HOMEBREW_CACHE": str(work / "cache"),
        "HOMEBREW_LOGS": str(work / "logs"),
        "HOMEBREW_TEMP": str(work / "temp"),
        "TMPDIR": str(work / "temp"),
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_TERMINAL_PROMPT": "0",
    }
    (work / "temp").mkdir()

    def run(*cmd, cwd=work):
        subprocess.run(cmd, cwd=cwd, env=env, check=True)

    run(sys.executable, "-B", ROOT / "deploy/homebrew.py", packages, "--python", python)
    run("git", "clone", "--depth", "1", "--no-tags", source.as_uri(), prefix)
    # Copy the matching, already verified Ruby runtime, never link back to the real prefix.
    relative = Path("Library/Homebrew/vendor/portable-ruby")
    ruby = (source / relative / "current").resolve()
    (prefix / relative).mkdir(exist_ok=True, parents=True)
    shutil.copytree(ruby, prefix / relative / ruby.name, symlinks=True)
    (prefix / relative / "current").symlink_to(ruby.name)
    brew = prefix / "bin/brew"
    for flag, expected in (("--prefix", prefix), ("--cellar", prefix / "Cellar")):
        resolved = subprocess.check_output(
            [brew, flag], text=True, env=env, cwd=work
        ).strip()
        if Path(resolved).resolve() != expected:
            raise RuntimeError("Refusing to modify a non-isolated prefix")
    tap = packages / "tap"
    run("git", "init", "-q", tap)
    run("git", "add", "Formula", cwd=tap)
    run(
        "git",
        "-c",
        "user.name=VEIL QA",
        "-c",
        "user.email=qa@example.invalid",
        "-c",
        "commit.gpgsign=false",
        "commit",
        "-qm",
        "Local installation smoke test",
        cwd=tap,
    )
    run(brew, "tap", "odrm/preview", tap.as_uri())
    for formula in ("odrm-watch", "odrm-local"):
        run(brew, "install", "--formula", "odrm/preview/" + formula)
        run(brew, "test", "odrm/preview/" + formula)
    run(prefix / "bin/odrm", "init-signer", "--out", home / "qa.key")
    run(brew, "uninstall", "odrm/preview/odrm-local")
    assert (
        not (prefix / "bin/odrm").exists()
        and (prefix / "share/odrm-watch/index.html").is_file()
    )
    run(brew, "uninstall", "odrm/preview/odrm-watch")
    assert (
        not (prefix / "share/odrm-watch").exists()
        and (home / "qa.key").stat().st_size == 32
    )
    run(brew, "untap", "odrm/preview")
    print(
        "Clean Homebrew install, both formula tests, owner retention and uninstall passed."
    )


if __name__ == "__main__":
    # A brew prefix inside the system temporary directory is writable by build sandbox children.
    with tempfile.TemporaryDirectory(
        dir=Path.home(), prefix=".odrm-brew-"
    ) as directory:
        exercise(Path(directory).resolve())
