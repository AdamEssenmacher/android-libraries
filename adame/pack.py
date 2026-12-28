#!/usr/bin/env python3
"""Packs one AdamE.Firebase.Android.* line: python3 adame/pack.py 27.3

Upstream's config.json is only read. The generated config binds only the packages in `ours`; every other
dependency is the newest package already on NuGet.org, so nothing depends on a package only this fork has."""
import json, re, shutil, subprocess, sys, urllib.request, zipfile, xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LINE = sys.argv[1]
line = json.loads((ROOT / "adame/lines" / f"{LINE}.json").read_text())
GEN, WORK = f"generated-adame-{LINE}", f"output-adame-{LINE}"
FEED = ROOT / "output-adame-feed"
REPO = "https://github.com/AdamEssenmacher/android-libraries"
upstream = json.loads((ROOT / "config.json").read_text())[0]
GOOGLE, CENTRAL = "https://dl.google.com/dl/android/maven2", "https://repo1.maven.org/maven2"
FB, JAVALITE = "com.google.firebase", "com.google.protobuf:protobuf-javalite"

def get(url):
    with urllib.request.urlopen(url, timeout=30) as r: return r.read()
def tup(v): return tuple(int(x) for x in re.findall(r"\d+", v.split("-")[0]))
def run(*cmd): subprocess.run(list(map(str, cmd)), cwd=ROOT, check=True)
def nuget(v): a, b = v.split(".", 1); return f"{int(a) + 100}.{b}"

def bound(group, artifact, version, nid, asm, nv, **extra):
    return dict(groupId=group, artifactId=artifact, version=version, nugetId=nid, assemblyName=asm,
                nugetVersion=nv, type="androidlibrary", **extra)

ours = [
    # grpc-core is named so the revision with dotnet/android-libraries#1490's fix is the floor.
    bound(FB, "firebase-firestore", line["firestore"], "AdamE.Firebase.Android.Firestore", "Xamarin.Firebase.Firestore",
          nuget(line["firestore"]), extraDependencies="com.google.guava.guava,io.grpc.grpc-core"),
    bound(FB, "protolite-well-known-types", line["protolite"], "AdamE.Firebase.Android.ProtoliteWellKnownTypes",
          "Xamarin.Firebase.ProtoliteWellKnownTypes", nuget(line["protolite"])),
    bound("com.google.re2j", "re2j", line["re2j"], "AdamE.Google.Android.Re2J", "Xamarin.Google.Re2J",
          line["re2j"] + ".0", mavenRepositoryType="MavenCentral"),
    # Upstream dropped this package (dotnet/android-libraries#1633) but still has its binding metadata.
    bound(FB, "firebase-appcheck-debug", line["appcheckDebug"], "AdamE.Firebase.Android.AppCheck.Debug",
          "Xamarin.Firebase.AppCheck.Debug", nuget(line["appcheckDebug"])),
]
# Held upstream for the same protobuf reason as Firestore. Only the lines that name a version pack them.
for key, artifact, name in (("inappmessaging", "firebase-inappmessaging", "InAppMessaging"),
                            ("inappmessaging", "firebase-inappmessaging-display", "InAppMessaging.Display"),
                            ("perf", "firebase-perf", "Perf")):
    if key in line:
        ours.append(bound(FB, artifact, line[key], f"AdamE.Firebase.Android.{name}", f"Xamarin.Firebase.{name}", nuget(line[key])))

def dependencies(a):
    base = CENTRAL if a.get("mavenRepositoryType") else GOOGLE
    path = f"{a['groupId'].replace('.', '/')}/{a['artifactId']}/{a['version']}/{a['artifactId']}-{a['version']}.pom"
    ns = {"m": "http://maven.apache.org/POM/4.0.0"}
    for d in ET.fromstring(get(f"{base}/{path}")).findall("m:dependencies/m:dependency", ns):
        if d.findtext("m:scope", "compile", ns) in ("compile", "runtime"):
            yield f"{d.findtext('m:groupId', '', ns)}:{d.findtext('m:artifactId', '', ns)}", d.findtext("m:version", "0", ns)

needed = {}
for a in ours:
    for key, v in dependencies(a): needed[key] = max(needed.get(key, "0"), v, key=tup)
for key in ("com.google.guava:guava", "io.grpc:grpc-core"): needed.setdefault(key, "0")
for a in ours: needed.pop(f"{a['groupId']}:{a['artifactId']}", None)

def published(key):
    group, artifact = key.split(":")
    entry = next(x for x in upstream["artifacts"] if (x["groupId"], x["artifactId"]) == (group, artifact) and not x.get("dependencyOnly"))
    nid = entry["nugetId"]
    versions = [v for v in json.loads(get(f"https://api.nuget.org/v3-flatcontainer/{nid.lower()}/index.json"))["versions"] if "-" not in v]
    pick = line["pins"].get(key) or max((v for v in versions if tup(v) <= tup(entry["nugetVersion"])), key=tup)
    if pick not in versions: sys.exit(f"{nid} {pick} isn't on NuGet.org")
    t = list(tup(pick))
    if group in (FB, "com.google.android.gms"): t[0] -= 100
    maven, minimum = ".".join(map(str, t[:3])), needed[key]
    if tup(maven) < tup(minimum):
        why = line["belowGoogleMinimum"].get(key) or line["belowGoogleMinimum"].get(f"{group}:*")
        if not why: sys.exit(f"{nid} {pick} is below the {minimum} Google asks for, and lines/{LINE}.json doesn't allow it")
        print(f"ALLOWED below Google's minimum: {nid} {pick} (wants {minimum})")
        maven = minimum  # what the binderator checks against the POM; the package still gets the NuGet version
    return dict(groupId=group, artifactId=artifact, version=maven, nugetId=nid, nugetVersion=pick, dependencyOnly=True)

with ThreadPoolExecutor(8) as pool: deps = list(pool.map(published, needed))
for d in deps: print(f"  {d['nugetId']} {d['nugetVersion']}")

for d in (GEN, WORK): shutil.rmtree(ROOT / d, ignore_errors=True)
(ROOT / WORK).mkdir(); FEED.mkdir(exist_ok=True)
templates = json.loads(json.dumps(upstream["templateSets"]).replace('"generated/', f'"{GEN}/')
                       .replace("source/AndroidXNuGetReadMe.cshtml", "adame/readme.cshtml"))
templates[0]["templates"] = [t for t in templates[0]["templates"] if "Rsp" not in t["templateFile"] and "SolutionFilter" not in t["templateFile"]]
# Upstream's config names a Go license file its repository doesn't have; RE2/J needs it.
licenses = [dict(l, file="adame/licenses/go.txt") if l["file"].endswith("/go.txt") else l for l in upstream["licenses"]]
config = dict(slnFile=f"{GEN}/AdamE.sln", generatedDir=GEN, externalsDir=f"{WORK}/externals", nugetVersionSuffix=line["suffix"],
              strictRuntimeDependencies=True, additionalProjects=[], licenses=licenses, templateSets=templates, artifacts=ours + deps)

# The binderator project expects upstream's setup step to have downloaded this; the Android workload has it too.
maven = ROOT / "tools/Microsoft.Android.Sdk.Windows.35.0.61/tools/Java.Interop.Tools.Maven.dll"
if not maven.exists():
    dotnet = Path(subprocess.run(["dotnet", "--list-sdks"], capture_output=True, text=True, check=True).stdout.split("[")[1].split("]")[0]).parent
    found = sorted(dotnet.glob("packs/Microsoft.Android.Sdk.*/*/tools/Java.Interop.Tools.Maven.dll"), key=lambda f: tup(f.parts[-3]))
    if not found: sys.exit("Install the .NET Android workload first")
    maven.parent.mkdir(parents=True, exist_ok=True); shutil.copy(found[0], maven)

cfg = ROOT / WORK / "config.json"; cfg.write_text(json.dumps([config], indent=2))
run("dotnet", "run", "--project", "util/Xamarin.AndroidBinderator/Xamarin.AndroidBinderator.Tool", "--", "binderate", "--config-file", cfg, "--base-path", ROOT)
if not (ROOT / GEN / "AdamE.sln").exists(): sys.exit("The binderator failed (it exits 0 on errors)")

for proj in (ROOT / GEN).glob("*/*.csproj"):  # Microsoft's icon isn't ours to use; this is the AdamE one from GoogleApisForiOSComponents
    text, n = re.subn(r"build\\icon\.png", lambda _: r"adame\icon.png", proj.read_text())
    if n != 1: sys.exit(f"Expected one icon file in {proj.name}, found {n}")
    # Credit Microsoft for the bindings it wrote, as GoogleApisForiOSComponents does. It has never published RE2/J.
    official = re.search(r"<AssemblyName>(.+?)</AssemblyName>", text)[1]
    if official == "Xamarin.Google.Re2J":
        authors, rights = "Adam Essenmacher", ""
        about = "Unofficial package by Adam Essenmacher, built with the tooling from Microsoft's dotnet/android-libraries."
    else:
        authors, rights = "Microsoft, Adam Essenmacher", "© Microsoft Corporation. All rights reserved. "
        about = f"Unofficial fork by Adam Essenmacher of Microsoft's {official} package."
    for old, new in (("      $(Title)", f"      $(Title) {about} Not published or supported by Microsoft or Google."),
                     ("    <PackageIcon>", f"    <Authors>{authors}</Authors>\n    <Company>Adam Essenmacher</Company>\n"
                                           f"    <Copyright>{rights}© 2026, Adam Essenmacher.</Copyright>\n    <PackageIcon>"),
                     (r"source\PackageLicense.md", r"adame\PackageLicense.md")):
        if text.count(old) != 1: sys.exit(f"Expected one {old.strip()} in {proj.name}")
        text = text.replace(old, new)
    proj.write_text(text)

def rewrite(path, drop):
    tmp = path.with_suffix(".tmp"); n = 0
    with zipfile.ZipFile(path) as src, zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as dst:
        for i in src.infolist():
            data = drop(i.filename, src.read(i))
            if data is None: n += 1
            else: dst.writestr(i, data)
    tmp.replace(path); return n

ext = ROOT / WORK / "externals"
for aar in ext.rglob("*.aar"): rewrite(aar, lambda name, data: None if name == "lint.jar" else data)  # as upstream does
if line["stripClassesAlsoInJavaLite"]:
    v = ".".join(map(str, tup(line["pins"][JAVALITE])[:3]))
    jl = ROOT / WORK / "javalite.jar"; jl.write_bytes(get(f"{CENTRAL}/com/google/protobuf/protobuf-javalite/{v}/protobuf-javalite-{v}.jar"))
    dup = {n for n in zipfile.ZipFile(jl).namelist() if n.endswith(".class")}
    jar = ROOT / WORK / "classes.jar"
    aar = ext / FB / "protolite-well-known-types.aar"
    jar.write_bytes(zipfile.ZipFile(aar).read("classes.jar"))
    names = [n for n in zipfile.ZipFile(jar).namelist() if n in dup]
    if any(not n.startswith("com/google/protobuf/DescriptorProtos") for n in names): sys.exit("JavaLite duplicates more than DescriptorProtos")
    print(f"Stripped {rewrite(jar, lambda name, data: None if name in dup else data)} duplicate classes from Protolite")
    with (ROOT / GEN / f"{FB}.protolite-well-known-types/readme.md").open("a") as f:
        f.write("\n## Changed from Google's library\n\nThe `com.google.protobuf.DescriptorProtos` classes are removed, because "
                "`Xamarin.Protobuf.JavaLite` 4.x\nhas them too and an app can't contain both.\n")
    rewrite(aar, lambda name, data: jar.read_bytes() if name == "classes.jar" else data)

run("dotnet", "pack", f"{GEN}/AdamE.sln", "-c", "Release", "-nologo", "-v", "q", "-o", FEED,
    "-p:Owners=Adam Essenmacher", f"-p:PackageProjectUrl={REPO}/tree/adame/firestore-packages/adame",
    f"-p:RepositoryUrl={REPO}.git", "-p:SupportedOSPlatformVersion=24.0",
    # Upstream's feed mirrors NuGet.org but lacks some packages.
    "-p:RestoreAdditionalProjectSources=https://api.nuget.org/v3/index.json",
    "-p:PublicAPIShippedFile=", "-p:PublicAPIUnshippedFile=", f"-p:CustomAfterMicrosoftCommonTargets={ROOT}/adame/pack.targets")
