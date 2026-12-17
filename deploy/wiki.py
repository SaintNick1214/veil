"""Validate local guide navigation and write a new, untracked GitHub Wiki tree."""

from __future__ import annotations

import argparse
import re
import shutil
from pathlib import Path

DOCS = Path(__file__).resolve().parents[1] / "docs"
SOURCE = DOCS / "wiki"
REPO = "https://github.com/SaintNick1214/veil"
WIKI = REPO + "/wiki"
IMAGE = "https://raw.githubusercontent.com/wiki/SaintNick1214/veil/"
LINK = re.compile(r"\]\(([^)\s]+)\)")


# Keep the exporter from treating a missing or unsafe local path as a
# link to a published file. The guides may point to code and fixtures too.
PROJECT_LINK = re.compile(
    r"(?:README(?:-DESKTOP)?\.md|CHANGELOG\.md|LICENSE|COMMERCIAL\.md|THIRD_PARTY\.md|compose(?:\.queue)?\.yaml"
    r"|(?:deploy|docs|grid|integrations|odrm|packaging|tests)/(?:[\w-]+/)*[\w-]+\.(?:md|py|json|cs|conf)"
    r"|integrations/jellyfin/LICENSE|static/orbit\.mp4)"
)


def project_link(target: str, ref: str) -> str | None:
    if target.startswith("../../"):
        path = target[6:]
    elif target.startswith("../"):
        path = "docs/" + target[3:]
    else:
        return None
    if not PROJECT_LINK.fullmatch(path):
        return None
    root = DOCS.parent.resolve()
    candidate = root / path
    if candidate.resolve() != candidate or not candidate.is_file():
        return None
    return f"{REPO}/blob/{ref}/{path}"


def render(ref: str = "main"):
    files = {src.name: src for src in SOURCE.glob("*.md")}
    pages = set(files) - {"_Sidebar.md", "_Footer.md"}
    content = {}
    images = set()
    for name, src in files.items():
        nav = set()

        def convert(match, name=name, nav=nav):
            target = match[1]
            if target.startswith(("https://", "http://", "#")):
                return match[0]
            path, _, anchor = target.partition("#")
            if path.startswith("images/") and re.fullmatch(r"images/[\w-]+\.png", path):
                if (SOURCE / path).resolve() != SOURCE / path or not (
                    SOURCE / path
                ).is_file():
                    raise ValueError(f"{name}: missing image {path}")
                images.add(path)
                link = IMAGE + path
            elif path in pages:
                nav.add(path)
                link = WIKI if path == "README.md" else WIKI + "/" + Path(path).stem
            elif source_link := project_link(path, ref):
                link = source_link
            else:
                raise ValueError(f"{name}: unresolved local reference {path}")
            return "](" + link + ("#" + anchor if anchor else "") + ")"

        output = "Home.md" if name == "README.md" else name
        body = LINK.sub(convert, src.read_text(encoding="utf-8"))
        if name in {"README.md", "_Sidebar.md"} and pages - {name} - nav:
            raise ValueError(f"{name}: missing pages {sorted(pages - {name} - nav)}")
        if output in content:
            raise ValueError(f"Duplicate page {output}")
        content[output] = body
    if not {"Home.md", "_Sidebar.md", "_Footer.md"} <= set(content):
        raise ValueError("Missing the guide index, sidebar or footer")
    return content, images


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path, help="New output directory")
    parser.add_argument(
        "--release",
        help="Pin repository links to a published version such as v6.1.0 (default: main)",
    )
    args = parser.parse_args()
    if args.release is not None and not re.fullmatch(r"v[0-9]+\.[0-9]+\.[0-9]+", args.release):
        parser.error("--release must be a version tag such as v6.1.0")
    content, images = render(args.release or "main")
    dest = args.destination.resolve()
    if dest.is_relative_to(SOURCE.resolve()) or dest.exists():
        parser.error("Use a new destination outside the source guide directory.")
    dest.mkdir(parents=True)
    (dest / "images").mkdir()
    for name, body in content.items():
        (dest / name).write_text(body, encoding="utf-8")
    for image in images:
        shutil.copyfile(SOURCE / image, dest / image)
    print(
        f"Exported {len(content) - 2} pages, sidebar, footer and {len(images)} images."
    )


if __name__ == "__main__":
    main()
