# AdamE.Firebase.Android packages

A temporary, unofficial line of Firestore packages for .NET for Android, until dotnet/android-libraries publishes
Firestore 27 ([#1564](https://github.com/dotnet/android-libraries/pull/1564)). Everything of ours is in this folder.
The branch also merges #1564, for its binding metadata, keeping main's `config.json`.

    python3 adame/pack.py 27.3     # or 26.6; packages go to output-adame-feed/

`lines/*.json` holds each line's versions. `pack.py` reads upstream's `config.json`, binds only Firestore, Protolite and
RE2/J, and takes every other dependency from NuGet.org. It fails if a dependency is older than Google asks for, unless the
line's `belowGoogleMinimum` allows it.

- Packages keep the official assembly names, so an app can't also use the official Firestore or Protolite package.
- 26.6 removes `DescriptorProtos` from Protolite: JavaLite 4.x has the same classes.
- 27.3 runs on JavaLite 4.35.1 and gRPC 1.82, below the 4.36.1 and 1.84 Google asks for: NuGet.org has no newer ones.
