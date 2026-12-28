#!/usr/bin/env python3
"""Collects and checks the packages to publish: python3 adame/release.py OUT COMMIT VERSION_SUFFIX FEED [FEED ...]

Give the 27.3 line's folder first. Both lines build the same RE2/J version, and only the first copy is kept."""
import json, os, re, shutil, sys, urllib.error, urllib.request, zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
out, commit, suffix, feeds = Path(sys.argv[1]), sys.argv[2], sys.argv[3], [Path(f) for f in sys.argv[4:]]
SHARED = "AdamE.Google.Android.Re2J"
errors, packages = [], {}

def published(nid):
    try:
        with urllib.request.urlopen(f"https://api.nuget.org/v3-flatcontainer/{nid.lower()}/index.json", timeout=30) as r:
            return json.loads(r.read())["versions"]
    except urllib.error.HTTPError as e:
        if e.code == 404: return []
        raise

for feed in feeds:
    for path in sorted(feed.glob("*.nupkg")):
        with zipfile.ZipFile(path) as z:
            names = z.namelist()
            spec = z.read(next(n for n in names if n.endswith(".nuspec"))).decode("utf-8-sig")
            nid, version = (re.search(rf"<{k}>(.+?)</{k}>", spec)[1] for k in ("id", "version"))
            if (nid, version) in packages:
                if nid != SHARED: errors.append(f"{path.name} is in more than one folder")
                continue
            packages[nid, version] = path, re.findall(r'<dependency id="(.+?)" version="(.+?)"', spec)
            if not nid.startswith("AdamE."): errors.append(f"{nid} isn't an AdamE package")
            if not version.endswith(suffix): errors.append(f"{nid} {version} doesn't end in {suffix}")
            if f'commit="{commit}"' not in spec: errors.append(f"{path.name} wasn't built from {commit}")
            for file, source in (("icon.png", "icon.png"), ("LICENSE.md", "PackageLicense.md")):
                if file not in names or z.read(file) != (ROOT / "adame" / source).read_bytes(): errors.append(f"{path.name} has the wrong {file}")

expected = 0
for f in (ROOT / "adame/lines").glob("*.json"):
    line = json.loads(f.read_text()); expected += 3 + 2 * ("inappmessaging" in line) + ("perf" in line)
if len(packages) != expected + 1: errors.append(f"Expected {expected + 1} packages, found {len(packages)}")

needed = {d for _, deps in packages.values() for d in deps}
ids = sorted({n for n, _ in needed} | {n for n, _ in packages})
with ThreadPoolExecutor(8) as pool: online = dict(zip(ids, pool.map(published, ids)))
for nid, version in sorted(needed):
    if (nid, version) not in packages and version not in online[nid]: errors.append(f"Dependency {nid} {version} isn't on NuGet.org")
# A version that exists means the suffix wasn't raised. The workflow allows it when it isn't publishing.
if not os.environ.get("ALLOW_PUBLISHED"):
    errors += [f"{n} {v} is already on NuGet.org" for n, v in packages if v in online[n]]

if errors: sys.exit("\n".join(errors))
out.mkdir(parents=True)
for (nid, version), (path, _) in sorted(packages.items()):
    shutil.copy(path, out); print(nid, version)
