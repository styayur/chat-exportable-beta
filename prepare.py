"""Add attribution to the deployed copy of the verified historical preview."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys

SOURCE = "6114c3618c203e8cd78a8d5e095b8b84b48545f4"
ARCHIVE = "37d20898b28a3fbd7dfdb16be68f1d16706ffbb646fd89702781a5d9255459ae"
REPO = "https://github.com/styayur/chat-exportable"


def notices(root):
    yield "Production packages from the archived lock. Some may be omitted by the bundler."
    packages = json.loads((root / "package-lock.json").read_bytes())["packages"]
    for path, spec in sorted(packages.items()):
        if not path or spec.get("dev"):
            continue
        base = root / path
        if not base.resolve().is_relative_to((root / "node_modules").resolve()):
            raise ValueError(path)
        pkg = json.loads((base / "package.json").read_bytes())
        if pkg["version"] != spec["version"] or pkg["name"] != path.split("node_modules/")[-1]:
            raise ValueError(path)
        identity = pkg["name"] + "@" + pkg["version"]
        yield identity
        files = sorted(p for p in base.iterdir() if p.is_file() and not p.is_symlink()
                       and re.match(r"(licen[sc]e|notice|copying)", p.name, re.I))
        if identity == "remark-math@6.0.0":
            files.append(Path("notices/remark-math-6.0.0.txt"))
        if not files or not any(re.match(r"(licen[sc]e|copying|remark-math)", p.name, re.I) for p in files):
            raise ValueError(f"Missing licence for {identity}")
        for file in files:
            text = file.read_text(encoding="utf-8-sig").strip()
            if not text:
                raise ValueError(f"Empty notice for {identity}")
            yield text


def prepare(root, site):
    if subprocess.check_output(["git", "-C", root, "rev-parse", "HEAD"], text=True).strip() != SOURCE:
        raise ValueError("Unexpected upstream revision")
    deploy = os.environ["GITHUB_SHA"]
    if not re.fullmatch("[0-9a-f]{40}", deploy):
        raise ValueError("Deployment revision missing")
    page = site / "index.html"
    original = page.read_bytes()
    anchor = '<span id="about-license-value">MIT License</span>'
    if original.count(anchor.encode()) != 1:
        raise ValueError("Unexpected About layout")
    links = f"""<a href="./LICENSE.txt">{anchor}</a> ·
        <a href="{REPO}/tree/{SOURCE}" target="_blank" rel="noopener noreferrer">源码 / Source {SOURCE[:12]}</a> ·
        <a href="./THIRD-PARTY.txt">第三方 / Notices</a> ·
        <a href="./build-meta.json">部署 / Build {deploy[:12]}</a> ·
        <a href="{REPO}/releases/tag/v0.10.0-rc.1">发行 / Release</a> ·
        <a href="{REPO}-beta/security/policy">安全 / Security</a>"""
    updated = original.replace(anchor.encode(), links.encode())
    page.write_bytes(updated)
    worker = site / "sw.js"
    revision = hashlib.sha256(updated).hexdigest()
    script, count = re.subn(r'(url:"index.html",revision:")[a-f0-9]+(")',
                            lambda m: m[1] + revision + m[2], worker.read_text("utf8"))
    if count != 1:
        raise ValueError("Unexpected precache manifest")
    worker.write_text(script, encoding="utf8")
    (site / "LICENSE.txt").write_bytes((root / "LICENSE").read_bytes())
    (site / "THIRD-PARTY.txt").write_text("\n\n".join(notices(root)) + "\n", encoding="utf8")
    record = dict(version="0.10.0-rc.1", source=SOURCE, deployment=deploy,
                  archive_sha256=ARCHIVE, original_index_sha256=hashlib.sha256(original).hexdigest(),
                  deployed_index_sha256=revision, deployment_source=REPO + "-beta/tree/" + deploy)
    (site / "build-meta.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf8")


if __name__ == "__main__":
    prepare(Path(sys.argv[1]), Path(sys.argv[2]))
