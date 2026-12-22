#!/usr/bin/env python3
"""Install the unpacked KINAX skill or check a local copy. Standard library only."""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = """add_anchors citation_map dump_audit_summary fetch_fulltext fetch_geo html_to_md
init_topic mineru_to_md organize_raw paper_check register_papers render_catalog
render_checklist render_citations search_papers setup_kinax submission_check xml_to_md""".split()


def check(root: Path) -> None:
    entry = (root / "SKILL.md").read_text(encoding="utf-8")
    if not entry.startswith("---\nname: kinax\n"):
        raise ValueError("Expected a KINAX skill entry")
    version = re.search(r'^  version: "([^"]+)"$', entry, re.M)
    modules = set(re.findall(r"\]\((modules/[\w-]+\.md)\)", entry))
    if not version or len(modules) != 9 or list(root.rglob("SKILL.md")) != [root / "SKILL.md"]:
        raise ValueError("Expected one versioned skill with nine module links")
    for name in ("research-keys.env.example", "LICENSE"):
        if not (root / name).stat().st_size:
            raise ValueError(f"Empty resource: {name}")
    for doc in root.rglob("*.md"):
        body = doc.read_text(encoding="utf-8")
        for link in re.findall(r"\]\(([^) ]+)\)", body):
            if link.startswith(("#", "http:", "https:")):
                continue
            target = (doc.parent / link.split("#")[0]).resolve()
            if not target.is_relative_to(root) or not target.is_file() or not target.stat().st_size:
                raise ValueError(f"{doc.name}: inaccessible resource {link}")
    for name in SCRIPTS:
        path = root / "scripts" / (name + ".py")
        compile(path.read_bytes(), str(path), "exec")
    for template in ("catalog_template.html", "pending_checklist_template.html"):
        if not (root / "assets" / template).stat().st_size:
            raise ValueError(f"Empty template: {template}")

    with tempfile.TemporaryDirectory(prefix="kinax-check-") as tmp:
        topic = Path(tmp) / "offline"

        def run(script, *args):
            subprocess.run([sys.executable, "-I", "-B", "-X", "utf8", root / "scripts" / script,
                            topic, *args], cwd=tmp, check=True, timeout=30, stdout=subprocess.PIPE)

        run("init_topic.py", "--title", "Installation check", "--mode", "review")
        source = topic / "01_raw/exports/import.csv"
        source.write_text("title,year\nOffline installation check,2026\n", encoding="utf-8")
        run("register_papers.py", "--from", source)
        meta = json.loads((topic / "meta.json").read_text(encoding="utf-8"))
        if set(meta["papers"]) != {"P001"} or not (topic / "01_raw/参考文献总目录.html").is_file():
            raise ValueError("Offline import or HTML rendering failed")
    print(f"KINAX {version[1]} OK | Python {sys.version.split()[0]} | 9 modules | offline import | {root}")


def install(parent: Path, backup: Path | None) -> None:
    parent = parent.expanduser().resolve()
    dest = parent / "kinax"
    if dest.is_symlink() or dest.resolve() != dest or dest.is_relative_to(ROOT) or ROOT.is_relative_to(dest):
        raise ValueError("Use a separate destination, not a link or a nested copy")
    if (parent / "research-synthesis/SKILL.md").is_file():
        print("Existing research-synthesis found. Check its owner before retiring it.")
    if dest.exists():
        if not backup:
            raise ValueError("kinax already exists; check for local changes and specify --backup for an upgrade")
        backup = backup.expanduser().absolute()
        if backup.exists() or backup.is_symlink() or backup.resolve().is_relative_to(parent):
            raise ValueError("Choose an unused backup path outside the skills directory")
        if not (dest / "SKILL.md").read_text(encoding="utf-8").startswith("---\nname: kinax\n"):
            raise ValueError("Refusing to replace a different product")
        if (dest / ".git").exists():
            raise ValueError("Update this Git checkout with Git, not the ZIP installer")
    else:
        backup = None
    parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".kinax-stage-", dir=parent) as tmp:
        stage = Path(tmp) / "kinax"
        for name in ("SKILL.md", "LICENSE", "research-keys.env.example", "assets", "scripts", "modules", "references"):
            src = ROOT / name
            if src.is_dir():
                shutil.copytree(src, stage / name, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".env*"))
            else:
                stage.mkdir(exist_ok=True)
                shutil.copy2(src, stage / name)
        check(stage)
        if backup:
            backup.parent.mkdir(parents=True, exist_ok=True)
            dest.rename(backup)
        try:
            stage.rename(dest)
        except OSError:
            if backup:
                backup.rename(dest)
            raise
    print(f"Installed: {dest}")
    if backup:
        print(f"Previous copy: {backup}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--check", action="store_true", help="check this copy in a temporary workspace")
    action.add_argument("--to", type=Path, help="agent's skills directory (parent of kinax)")
    parser.add_argument("--backup", type=Path, help="unused path on the same drive for the previous version")
    args = parser.parse_args()
    if sys.version_info < (3, 10):
        parser.error("Python 3.10+ required")
    if args.check:
        if args.backup:
            parser.error("--backup requires --to")
        check(ROOT)
    else:
        install(args.to, args.backup)


if __name__ == "__main__":
    main()
