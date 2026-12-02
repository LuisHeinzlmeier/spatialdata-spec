"""Build the website: every version in versions.toml, each from its own branch or tag.

Each storage format version is checked out into a temporary git worktree, the text of the data
model version it encodes is copied in from its own branch (data-model, see [[data_model]] in
versions.toml), the website code in site/ is copied over its pages, and Sphinx builds it into
_site/data-model/<data model>/storage-format/<storage format>/. Each data model version is also
built on its own, from the newest storage format that encodes it, into
_site/data-model/<data model>/, where no storage format is selected. The site root is the
preferred version with the pages of the site itself (pages/): it holds the pages that show the
latest state for every version (version history, implementations), and the RFCs, from their own
branch (rfcs, see [rfcs] in versions.toml); every other build links to the RFCs there. Every
page's navigation lists
all versions, written when the page is built (site/_ext/static_nav.py), so that it works without
JavaScript; every deploy builds every version. Afterwards, the pages of all builds share the
assets of the root, and sitemap.xml lists the canonical URL of every page; versions.json lists the
versions for other tools.

    uv run build.py                                  # all versions, as published
    uv run build.py --ref my-branch                  # one branch or tag, as a preview
    uv run build.py --source ../spatialdata-spec     # a working copy of the content, as a preview
    uv run build.py --data-model-source ../dm        # every version, with a working copy of the data model
    uv run build.py --rfcs-source ../rfcs            # every version, with a working copy of the RFCs
    uv run build.py --site-url http://localhost:8000/ && python -m http.server -d _site
    uv run build.py --preview-of https://spatialdata-spec.scverse.org/  # a banner: "Preview, see ..."
"""

import argparse
import hashlib
import io
import json
import os
import posixpath
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import tomllib
from pathlib import Path
from urllib.parse import urlparse

HERE = Path(__file__).resolve().parent
WEB = HERE / "site"
DEFAULT_SITE_URL = "https://spatialdata-spec.scverse.org/"


def git(*args, check=True):
    return subprocess.run(["git", *args], cwd=HERE, check=check, capture_output=True, text=True)


def resolve(ref):
    """The commit-ish for a branch or tag; in CI, branches may exist only as origin/<branch>."""
    for candidate in (ref, f"origin/{ref}"):
        if git("rev-parse", "--verify", "--quiet", f"{candidate}^{{commit}}", check=False).returncode == 0:
            return candidate
    sys.exit(f"build.py: no branch or tag named {ref!r}")


def newest_patch(tag):
    """The newest patch release of a release tag, <part>-<version>: the tag <part>-<version>.<patch>
    with the highest patch number, or the tag itself if there is none."""
    patch = re.compile(re.escape(tag) + r"\.(\d+)")
    found = [t for t in git("tag", "--list", f"{tag}.*").stdout.split() if patch.fullmatch(t)]
    return max(found, key=lambda t: int(patch.fullmatch(t)[1]), default=tag)


BRANCH_SKIP = ("README.md", "LICENSE.md", ".github")  # of the branches data-model and rfcs, not pages
OVERLAID_AUTHORS = "data-model-authors.yml"  # the overlaid branch's authors.yml (see _ext/spec_authors.py)


def overlay(content, dest):
    """Copy the pages of a branch, tag or directory ({"ref": ...} or {"source": ...}) into dest.

    The text of a data model version (data-model.md, data-model-versions.md, img/) goes over the
    content of each storage format version, whose pages include it: the data model is written once,
    on the branch data-model, for every storage format. The RFCs (rfcs.md, rfcs/) go into the root
    build only."""
    if content.get("source"):
        ignore = shutil.ignore_patterns(".git", "authors.yml", *BRANCH_SKIP)
        shutil.copytree(content["source"], dest, ignore=ignore, dirs_exist_ok=True)
        if (Path(content["source"]) / "authors.yml").is_file():
            shutil.copy(Path(content["source"]) / "authors.yml", Path(dest) / OVERLAID_AUTHORS)
        return
    archive = subprocess.run(["git", "archive", resolve(content["ref"])], cwd=HERE, check=True, capture_output=True)
    with tarfile.open(fileobj=io.BytesIO(archive.stdout)) as tar:
        members = [m for m in tar.getmembers() if not m.name.startswith(BRANCH_SKIP)]
        for m in members:
            if m.name == "authors.yml":  # the branch's own authors.yml stays; this one is renamed
                m.name = OVERLAID_AUTHORS
        tar.extractall(dest, members=members, filter="data")


def copy_changelogs(changelogs, docs):
    """Copy the changelog of each part ({file: {"ref": ...} or {"source": ...}}) into docs: every
    build shows the changelogs of the development version, which also list the later releases. A
    branch without one (yet) is skipped."""
    for name, origin in changelogs.items():
        if origin.get("source"):
            path = Path(origin["source"]) / name
            if path.is_file():
                shutil.copy(path, docs / name)
            continue
        shown = git("show", f"{resolve(origin['ref'])}:{name}", check=False)
        if shown.returncode == 0:
            (docs / name).write_text(shown.stdout, encoding="utf-8", newline="\n")


def provenance(content, tag):
    """The commit the text of a build comes from ({"ref": ...} or {"source": ...}), its date, and
    the release tag of its version if that exists: the footer of each specification page links
    them (site/_templates/spec-source.html). None when no commit is known, e.g. for a directory
    that is not a git checkout."""
    if content.get("source"):
        source = Path(content["source"]).resolve()
        run = subprocess.run(["git", "-C", str(source), "rev-parse", "--show-toplevel"], capture_output=True, text=True)
        if run.returncode or Path(run.stdout.strip()).resolve() != source:  # not a checkout of its own
            return None
        head = subprocess.run(
            ["git", "-C", str(source), "log", "-1", "--format=%H %cs"], capture_output=True, text=True
        )
        status = subprocess.run(["git", "-C", str(source), "status", "--porcelain"], capture_output=True, text=True)
        ref, dirty = None, bool(status.stdout.strip())
    else:
        head = git("log", "-1", "--format=%H %cs", resolve(content["ref"]), check=False)
        ref, dirty = content["ref"], False
    if head.returncode or not head.stdout.strip():
        return None
    commit, date = head.stdout.split()
    info = {"ref": ref, "commit": commit, "date": date, "dirty": dirty}
    tagged = git("rev-parse", "--verify", "--quiet", f"refs/tags/{tag}^{{commit}}", check=False) if tag else None
    if tagged and tagged.returncode == 0:
        info["tag"] = tag
        info["released"] = tagged.stdout.strip() == commit and not dirty
    return info


PAGES = HERE / "pages"  # pages of the site itself, built only at the root (latest)


def path_of(version):
    if version.get("latest"):
        return ""
    if version.get("path"):
        return version["path"]
    if not version.get("storage_format"):  # a data model version on its own
        return f"data-model/{version['data_model']}"
    return f"data-model/{version['data_model']}/storage-format/{version['storage_format']}"


def data_models(versions):
    """One build per data model version, from the newest released storage format that encodes it, or,
    for a data model that only a draft encodes (the development version), from that draft."""
    builds = {}
    for v in sorted(versions, key=lambda v: bool(v.get("draft"))):
        builds.setdefault(v["data_model"], {"ref": v["ref"], "source": v.get("source"), "data_model": v["data_model"]})
    return list(builds.values())


def tree(versions, site_url):
    """The versions as listed in versions.json: data model versions, each with its storage formats."""
    models = {}
    for v in versions:
        if v.get("path"):  # previews are not listed
            continue
        model = models.setdefault(
            v["data_model"],
            {"version": v["data_model"], "url": f"{site_url}data-model/{v['data_model']}/", "storage_formats": []},
        )
        model["storage_formats"].append(
            {
                "version": v["storage_format"],
                "url": f"{site_url}{path_of(v)}/",
                **({"preferred": True} if v.get("preferred") else {}),
                **({"draft": True} if v.get("draft") else {}),
            }
        )
    return {"data_models": list(models.values())}


def build(version, listed, out, tmp, site_url, strict, preview_pr, preview_of):
    path = path_of(version)
    src = tmp / (path.replace("/", "-") or "latest")
    if version.get("source"):  # a checkout on disk, e.g. a pull request or a working copy
        shutil.copytree(
            version["source"], src, ignore=shutil.ignore_patterns(".git", ".site", ".venv", "_build", "_site")
        )
    else:
        git("worktree", "add", "--detach", "--quiet", str(src), resolve(version["ref"]))
    try:
        if version.get("data_model_from"):
            overlay(version["data_model_from"], src)
        # main and its tags hold the pages at the top level; older branches in docs/
        docs = src / "docs" if (src / "docs" / "index.md").exists() else src
        copy_changelogs(version.get("changelogs", {}), docs)
        shutil.copytree(WEB, docs, dirs_exist_ok=True)  # website code wins over anything in the content
        if version.get("latest"):
            shutil.copytree(PAGES, docs, dirs_exist_ok=True)
            overlay(version["rfcs_from"], docs)
            rfc_table(docs)
        else:
            link_root_pages(docs, site_url)
        env = {
            **os.environ,
            "SPEC_REF": version["ref"],
            "SPEC_DOC_PATH": docs.relative_to(src).as_posix().strip("."),
            "SPEC_PATH": path,
            "SPEC_DATA_MODEL": version.get("data_model", ""),
            "SPEC_DATA_MODEL_REF": version.get("data_model_from", {}).get("ref", ""),
            "SPEC_STORAGE_FORMAT": version.get("storage_format", ""),
            "SPEC_VERSIONS": json.dumps(listed),
            "SPEC_DRAFT": "1" if version.get("draft") else "0",
            "SPEC_LATEST": "1" if version.get("latest") else "0",
            "SPEC_PREVIEW_PR": preview_pr,
            "SPEC_PREVIEW_OF": preview_of,
            "SPEC_SOURCE": json.dumps(version.get("provenance", {})),
            "SITE_URL": site_url,
        }
        cmd = [sys.executable, "-m", "sphinx", "-b", "html", "-d", str(src / "_doctrees"), str(docs), str(out / path)]
        if strict:
            cmd += ["-W", "--keep-going"]
        print(f"--- {version['ref']} -> {path or '(root)'}/", flush=True)
        subprocess.run(cmd, env=env, check=True)
    finally:
        if not version.get("source"):
            git("worktree", "remove", "--force", str(src))


def rfc_header(path, head):
    """Write the authors, status, type and creation date of an RFC below its title, from its header."""
    text = path.read_text(encoding="utf-8")
    _, front, body = text.split("---\n", 2)
    title, rest = body.lstrip("\n").split("\n", 1)
    parts = [p.strip() for p in str(head.get("authors", "")).split(";") if p.strip()]
    lines = [f"**Authors:** {parts[0]}"] if parts else []
    lines += [p[0].upper() + p[1:] for p in parts[1:]]  # e.g. "Input from …"
    status = " · ".join(
        str(v)
        for v in (
            f"RFC {head['rfc']}",
            head.get("status"),
            head.get("type"),
            head.get("created") and f"created {head['created']}",
        )
        if v
    )
    block = (
        ":::{container} spec-status\n"
        + status
        + "\n:::\n\n"
        + ":::{container} spec-authors rfc-authors\n"
        + "\\\n".join(lines)
        + "\n:::\n"
    )
    path.write_text(f"---\n{front}---\n\n{title}\n\n{block}\n{rest}", encoding="utf-8")


def rfc_table(docs):
    """The table of RFCs on rfcs.md, from the headers of the numbered files in rfcs/ (not the template);
    a field missing from a header leaves its cell empty."""
    import yaml

    rows = []
    for path in sorted((docs / "rfcs").glob("[0-9]*.md")):
        head = yaml.safe_load(path.read_text(encoding="utf-8").split("---\n", 2)[1])
        rfc_header(path, head)
        rows.append(
            f"| {head['rfc']} | {{doc}}`{head['title']} <rfcs/{path.stem}>` | {head.get('type', '')} "
            f"| {head.get('authors', '')} | {head.get('status', '')} | {head.get('created', '')} |"
        )
    header = [
        "| No. | RFC | Type | Authors | Status | Created |",
        "|-----|-----|------|---------|--------|---------|",
    ]
    page = docs / "rfcs.md"
    text = page.read_text(encoding="utf-8")
    start, end = "% begin rfc-table\n", "% end rfc-table"
    table = "\n".join(header + rows) + "\n"
    page.write_text(text[: text.index(start) + len(start)] + table + text[text.index(end) :], encoding="utf-8")


# the pages that exist once, at the root: those of pages/ and the RFCs (rfcs.md, rfcs/)
ROOT_PAGES = sorted(p.stem for p in PAGES.glob("*.md")) + ["rfcs"]
# {doc}`text <page>`, {doc}`page`, {doc}`text <rfcs/0001-name>`
DOC_LINK = re.compile(r"\{doc\}`(?:([^`<]*?)\s*<)?/?((?:" + "|".join(ROOT_PAGES) + r")(?:/[^>`]*)?)>?`")
# {ref}`text <label>`, {ref}`label`
REF_LINK = re.compile(r"\{ref\}`(?:([^`<]*?)\s*<)?([^`<>]+)>?`")
LABEL = re.compile(r"^\(([^)]+)\)=\s*\n+#+ (.+)$", re.M)  # (label)= above a heading


def link_root_pages(docs, site_url):
    """In every build but the root, links to the pages that exist once, at the root, lead there;
    they leave the toctree, and the navigation lists them (site/_ext/static_nav.py)."""
    titles, labels = {}, {}
    for page in PAGES.glob("*.md"):
        text = page.read_text(encoding="utf-8")
        if h1 := re.search(r"^# (.+)$", text, re.M):
            titles[page.stem] = h1[1]
        for label, title in LABEL.findall(text):
            labels[label] = (page.stem, title)

    def doc(m):
        text = m[1] or titles.get(m[2])
        return f"[{text}]({site_url}{m[2]}.html)" if text else m[0]

    def ref(m):
        if m[2] not in labels:
            return m[0]
        page, title = labels[m[2]]
        return f"[{m[1] or title}]({site_url}{page}.html#{m[2]})"

    entry = re.compile(r"^(?:" + "|".join(ROOT_PAGES) + r")\n", re.M)  # an entry of a toctree
    for page in docs.rglob("*.md"):
        text = page.read_text(encoding="utf-8")
        new = entry.sub("", REF_LINK.sub(ref, DOC_LINK.sub(doc, text)))
        if new != text:
            page.write_text(new, encoding="utf-8")


ASSET_DIRS = ("_static", "_sphinx_design_static")


def _digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def share_assets(out):
    """Point the pages of every build to the assets of the root build where they are the same file, so
    that browsers load them once for all versions, and remove the copies."""
    builds = sorted(p.parent for p in out.rglob("searchindex.js"))  # one per Sphinx build
    shared = {
        path.relative_to(out).as_posix(): _digest(path)
        for name in ASSET_DIRS
        for path in (out / name).rglob("*")
        if path.is_file()
    }
    link = re.compile(r'((?:href|src)=")((?:\.\./)*)((?:' + "|".join(ASSET_DIRS) + r')/[^"?#]*)')
    for build_dir in builds:
        if build_dir == out:
            continue
        same = {
            rel
            for name in ASSET_DIRS
            for path in (build_dir / name).rglob("*")
            if path.is_file() and shared.get(rel := path.relative_to(build_dir).as_posix()) == _digest(path)
        }
        nested = [b for b in builds if b != build_dir and build_dir in b.parents]
        for page in build_dir.rglob("*.html"):
            rel = page.relative_to(build_dir)
            if rel.parts[0] in ASSET_DIRS or any(b in page.parents for b in nested):
                continue
            depth, to_root = len(rel.parts) - 1, posixpath.relpath(out.as_posix(), page.parent.as_posix())

            def root(m, depth=depth, to_root=to_root, same=same):
                if len(m.group(2)) // 3 != depth or m.group(3) not in same:
                    return m.group(0)  # not one of this build's shared assets
                return f"{m.group(1)}{to_root}/{m.group(3)}"

            page.write_text(link.sub(root, page.read_text(encoding="utf-8")), encoding="utf-8")
        for rel in same:
            (build_dir / rel).unlink()
        for name in ASSET_DIRS:  # remove the directories left empty
            for d in [*sorted((build_dir / name).rglob("*"), reverse=True), build_dir / name]:
                if d.is_dir() and not any(d.iterdir()):
                    d.rmdir()


PACKS = {"fa-brands": "fab", "fab": "fab", "fa-regular": "far", "far": "far", "fa-solid": "fas", "fas": "fas"}
_ICON = re.compile(r'(?:"([\w-]+)"|\b([a-z][\w]*)):\[(\d+),(\d+),\[[^\]]*\],"[0-9a-f]*",(?:"([^"]*)"|\["([^"]*)")')
_PLACEHOLDER = re.compile(r'<i ([^>]*?)class="([^"]*\bfa-[^"]*)"([^>]*)></i>')


def _icons(script):
    """The icons in the theme's fontawesome.js: {pack: {name: (width, height, path)}}. The script
    registers its packs in the order brands, regular, solid, each after the icons it holds."""
    text = script.read_text(encoding="utf-8")
    calls = sorted((m.start(), m.group(1)) for m in re.finditer(r'\(\s*"(fab|far|fas)"\s*,', text))
    icons = {}
    for m in _ICON.finditer(text):
        pack = next((p for at, p in calls if m.start() < at), None)
        if pack:
            name = m.group(1) or m.group(2)
            icons.setdefault(pack, {}).setdefault(name, (m.group(3), m.group(4), m.group(5) or m.group(6)))
    return icons


def inline_icons(out):
    """Write the Font Awesome icons into the pages as SVG, which the theme otherwise draws with a script
    after every page has loaded (so that icons flash on each click); then drop that script."""
    script = out / "_static" / "scripts" / "fontawesome.js"
    if not script.exists():
        return
    icons = _icons(script)

    def svg(m):
        classes = m.group(2).split()
        pack = next((PACKS[c] for c in classes if c in PACKS), "fas")
        name = next(
            (c[3:] for c in classes if c.startswith("fa-") and c not in PACKS and c[3:] in icons.get(pack, {})), None
        )
        if name is None:
            return m.group(0)
        width, height, path = icons[pack][name]
        keep = " ".join(c for c in classes if c not in PACKS)
        attrs = (m.group(1) + m.group(3)).strip()
        return (
            f'<svg class="svg-inline--fa {keep}" {attrs} aria-hidden="true" focusable="false" role="img" '
            f'xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}">'
            f'<path fill="currentColor" d="{path}"></path></svg>'
        ).replace("  ", " ")

    tag = re.compile(
        r'<script defer="defer" src="[^"]*_static/scripts/fontawesome\.js[^"]*"></script>\n?|<script defer src="[^"]*_static/scripts/fontawesome\.js[^"]*"></script>\n?'
    )
    for page in out.rglob("*.html"):
        text = page.read_text(encoding="utf-8")
        new = tag.sub("", _PLACEHOLDER.sub(svg, text))
        if new != text:
            page.write_text(new, encoding="utf-8")
    script.unlink()
    script.with_name("fontawesome.js.map").unlink(missing_ok=True)


def write_sitemap(out, site_url):
    """sitemap.xml with the canonical URL of every page, and robots.txt."""
    urls = set()
    for page in out.rglob("*.html"):
        rel = page.relative_to(out).as_posix()
        if rel.startswith(("_", "preview/")) or "/_" in rel or page.name in ("genindex.html", "search.html"):
            continue
        m = re.search(r'<link rel="canonical" href="([^"]+)"', page.read_text(encoding="utf-8"))
        if m and m.group(1).startswith(site_url):
            urls.add(m.group(1))
    entries = "\n".join(f"  <url><loc>{url}</loc></url>" for url in sorted(urls))
    (out / "sitemap.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        f'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n{entries}\n</urlset>\n',
        encoding="utf-8",
    )
    # read by crawlers only at the root of a domain: for a site below a path, the sitemap is
    # submitted in the search engine's console instead
    base = urlparse(site_url).path
    (out / "robots.txt").write_text(
        f"User-agent: *\nDisallow: {base}*_sources/\nDisallow: {base}preview/\n\nSitemap: {site_url}sitemap.xml\n",
        encoding="utf-8",
    )


def write_root(listed, out, site_url):
    (out / "versions.json").write_text(json.dumps(listed, indent=2) + "\n")
    (out / ".nojekyll").touch()  # serve _static/ as is on GitHub Pages
    share_assets(out)
    inline_icons(out)
    write_sitemap(out, site_url)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--versions", type=Path, default=HERE / "versions.toml", help="list of versions to build")
    parser.add_argument("--ref", help="build only this branch or tag, as a preview")
    parser.add_argument("--source", type=Path, help="build only this checkout of the content, as a preview")
    parser.add_argument(
        "--data-model-source", type=Path, help="build the data model from this checkout, as a preview of it"
    )
    parser.add_argument("--rfcs-source", type=Path, help="build the RFCs from this checkout, as a preview of them")
    parser.add_argument("--pr", default="", help="pull request number, for the preview banner")
    parser.add_argument(
        "--preview-of",
        default="",
        metavar="URL",
        help="a preview of the site published at URL: every page carries a banner that links there",
    )
    parser.add_argument("--site-url", default=os.environ.get("SITE_URL", DEFAULT_SITE_URL))
    parser.add_argument("--out", type=Path, default=HERE / "_site")
    parser.add_argument("--no-strict", dest="strict", action="store_false", help="do not fail on Sphinx warnings")
    args = parser.parse_args()
    site_url = args.site_url.rstrip("/") + "/"

    listing = tomllib.loads(args.versions.read_text())
    # each version's release tag is its newest patch release (storage-format-0.4.1 for 0.4); a version
    # built from its release tag is built from that patch, so a patch release needs no change here
    parts = [("storage-format", v, v["storage_format"]) for v in listing["version"]]
    parts += [("data-model", d, d["version"]) for d in listing.get("data_model", [])]
    for part, entry, number in parts:
        entry["tag"] = newest_patch(f"{part}-{number}")
        if entry.get("ref") == f"{part}-{number}":
            entry["ref"] = entry["tag"]
    versions = listing["version"]
    # the branch, tag or directory of each data model version (none: in the storage format's own)
    data_model_from = {d["version"]: d for d in listing.get("data_model", [])}
    if args.data_model_source:
        for d in data_model_from.values():
            d["source"] = args.data_model_source
    if sum(bool(v.get("preferred")) for v in versions) != 1:
        sys.exit("build.py: exactly one version in versions.toml must be preferred")
    listed = tree(versions, site_url)
    preferred = next(v for v in versions if v.get("preferred"))
    preview = args.ref or args.source
    if preview:  # one version, listed next to the published ones
        versions = [
            {
                "ref": args.ref or "storage-format",
                "source": args.source,
                "path": "preview",
                "draft": True,
            }
        ]
    else:
        # the root: the preferred version with the pages of the site, which show the latest state
        # (version history, implementations) for every version
        rfcs = {"source": args.rfcs_source} if args.rfcs_source else listing["rfcs"]
        latest = {"ref": preferred["ref"], "source": preferred.get("source"), "latest": True, "rfcs_from": rfcs}
        versions = [latest, *data_models(versions), *versions]
    # the changelogs of the development version, for every build; a preview shows its own
    changelogs = {
        "data-model-changelog.md": {"source": args.data_model_source}
        if args.data_model_source
        else {"ref": "data-model"},
        "storage-format-changelog.md": {"ref": "storage-format"},
    }
    for version in versions:
        own = version.get("path") == "preview" or version.get("draft")
        version["changelogs"] = {k: v for k, v in changelogs.items() if not (own and k.startswith("storage-format"))}
    # the release tag of each storage format version, by the branch or tag its text comes from
    release_tags = {v["ref"]: v["tag"] for v in listing["version"]}
    dev_models = {v["data_model"] for v in listing["version"] if v.get("draft")}
    for version in versions:  # the root and a preview show the data model of the preferred version
        model = version.get("data_model") or preferred["data_model"]
        if model in data_model_from:
            version["data_model_from"] = data_model_from[model]
        sources = {
            "content": provenance(version, release_tags.get(version["ref"])),
            "data_model": provenance(version["data_model_from"], version["data_model_from"]["tag"])
            if version.get("data_model_from")
            else None,
        }
        version["provenance"] = {k: v for k, v in sources.items() if v}
        if version.get("draft") or model in dev_models:  # the development version: since the last release
            since = {
                "content": preferred["tag"],
                "data_model": data_model_from.get(preferred["data_model"], {}).get("tag"),
            }
            for part, tag in since.items():
                found = git("rev-parse", "--verify", "--quiet", f"refs/tags/{tag}^{{commit}}", check=False)
                if part in version["provenance"] and tag and found.returncode == 0:
                    version["provenance"][part]["since"] = tag

    shutil.rmtree(args.out, ignore_errors=True)
    args.out.mkdir(parents=True, exist_ok=True)  # a server may hold the emptied directory open
    with tempfile.TemporaryDirectory(prefix="spec-site-") as tmp:
        for version in versions:
            build(version, listed, args.out, Path(tmp), site_url, args.strict, args.pr, args.preview_of)
    git("worktree", "prune")
    if not preview:
        write_root(listed, args.out, site_url)


if __name__ == "__main__":
    main()
