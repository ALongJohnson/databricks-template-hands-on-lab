"""Render and validate a guide lab (spec `kind: guide_lab`).

A guide lab is a short, page-per-step workshop with no fixed data contract: pages live in
templates/guide-lab/docs, the navigation comes from the spec's `nav` list, and every value a
page needs (names, URLs, track links) comes from the spec. Use it for setup days and
prompt-driven workshops where the attendee brings their own data.
"""
from __future__ import annotations

import re
import shutil
from pathlib import Path

import yaml
from jinja2 import Environment, FileSystemLoader, StrictUndefined

ROOT = Path(__file__).resolve().parent.parent
TEMPLATES = ROOT / "templates" / "guide-lab"
DOCS_OUT = ROOT / "docs" / "eng"
SHARED_ASSETS = ROOT / "docs" / "assets"
REQUIRED = {"lab": ["title", "short_title", "site_url", "repo_url", "duration"],
            "naming": ["profile", "catalog", "schema", "pipeline", "project"],
            "tracks": ["one", "two"]}
SECRET = re.compile(r"(dapi[0-9a-f]{20,}|sk-[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16})")


def is_guide_lab(spec_path: Path) -> bool:
    with open(spec_path) as fh:
        return (yaml.safe_load(fh) or {}).get("kind") == "guide_lab"


def _load(workshop_dir: Path) -> dict:
    return yaml.safe_load((workshop_dir / "workshop.yaml").read_text())


def _nav_pages(nav: list) -> list[str]:
    pages = []
    for item in nav:
        for value in item.values():
            if isinstance(value, str):
                pages.append(value)
            else:
                pages.extend(_nav_pages(value) if isinstance(value[0], dict) else value)
    return pages


def validate(workshop_dir: Path) -> tuple[list[str], list[str]]:
    errors, warns = [], []
    s = _load(workshop_dir)
    for section, keys in REQUIRED.items():
        for k in keys:
            if k not in (s.get(section) or {}):
                errors.append(f"missing {section}.{k}")
    if not s.get("nav"):
        errors.append("missing nav")
    else:
        for page in _nav_pages(s["nav"]):
            if not (TEMPLATES / "docs" / f"{page}.j2").is_file():
                errors.append(f"nav page {page} has no template docs/{page}.j2")
    for p in [workshop_dir / "workshop.yaml", *TEMPLATES.rglob("*.j2")]:
        t = p.read_text(errors="ignore")
        if "\u2014" in t:
            errors.append(f"em dash in {p.relative_to(ROOT)} (use a colon, comma or parentheses)")
        if SECRET.search(t):
            errors.append(f"possible secret in {p.relative_to(ROOT)}")
    if not (TEMPLATES / "zensical.toml.j2").is_file():
        errors.append("missing templates/guide-lab/zensical.toml.j2")
    return errors, warns


def render(workshop_dir: Path) -> None:
    s = _load(workshop_dir)
    env = Environment(loader=FileSystemLoader(str(TEMPLATES)), undefined=StrictUndefined,
                      trim_blocks=True, lstrip_blocks=True, keep_trailing_newline=True, autoescape=False)
    ctx = {"s": s, "n": s["naming"], "t": s["tracks"], "links": s.get("links", {})}

    if DOCS_OUT.exists():
        shutil.rmtree(DOCS_OUT)
    DOCS_OUT.mkdir(parents=True)

    for tpl in sorted((TEMPLATES / "docs").rglob("*.md.j2")):
        rel = tpl.relative_to(TEMPLATES / "docs").as_posix()
        text = env.get_template(f"docs/{rel}").render(**ctx)
        text = re.sub(r"[ \t]+\n", "\n", text)
        text = re.sub(r"\n{3,}", "\n\n", text)
        out = DOCS_OUT / rel[: -len(".j2")]
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text)

    (ROOT / "zensical.eng.toml").write_text(env.get_template("zensical.toml.j2").render(**ctx))

    assets_out = DOCS_OUT / "assets"
    shutil.copytree(SHARED_ASSETS, assets_out)
    if (workshop_dir / "images").is_dir():
        shutil.copytree(workshop_dir / "images", assets_out / "images", dirs_exist_ok=True)
    pages = sum(1 for _ in DOCS_OUT.rglob("*.md"))
    print(f"Rendered {workshop_dir.relative_to(ROOT)} (guide lab): {pages} pages")
