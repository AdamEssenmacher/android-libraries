# AdamE.Firebase.Android packages

A temporary, unofficial fork by Adam Essenmacher of Microsoft's Firebase bindings for .NET for Android, for libraries that
[dotnet/android-libraries](https://github.com/dotnet/android-libraries) doesn't publish or holds at an old version. Not
published or supported by Microsoft or Google. When the official packages catch up, move back to them.

| Package | 26.6 line (Firebase 34) | 27.3 line (Firebase 35) | Why |
|-|-|-|-|
| `AdamE.Firebase.Android.Firestore` | 126.6.0 | 127.3.0 | Official one is held at 126.0.2 ([#1563](https://github.com/dotnet/android-libraries/issues/1563)) |
| `AdamE.Firebase.Android.ProtoliteWellKnownTypes` | 118.0.1 | 119.0.0 | Firestore needs it |
| `AdamE.Google.Android.Re2J` | 1.6.0 | 1.6.0 | Firestore needs it |
| `AdamE.Firebase.Android.AppCheck.Debug` | 119.4.1 | 120.1.0 | Official one stopped at 118.0.0 ([#1633](https://github.com/dotnet/android-libraries/issues/1633)) |
| `AdamE.Firebase.Android.InAppMessaging` and `.InAppMessaging.Display` | - | 123.0.1 | Official ones are held at 122.0.3, for the same protobuf reason |
| `AdamE.Firebase.Android.Perf` | - | 123.0.2 | Official one is held at 122.0.6, for the same protobuf reason |

Use one line for the whole app: the 27.3 line goes with the official Firebase 35 packages (Common 123, Auth 125), the
26.6 line with Firebase 34 (Common 122).

- Packages keep the official assembly names, so an app can't also use the official package for the same library.
- 26.6 removes `DescriptorProtos` from Protolite: JavaLite 4.x has the same classes.
- 27.3 runs on JavaLite 4.35.1 and gRPC 1.82, below the 4.36.2 and 1.84 Google asks for: NuGet.org has no newer ones.
- The 26.6 line's Firestore can't share an app with the official In-App Messaging, which needs the official Protolite.
- Package authors are "Microsoft, Adam Essenmacher", except Re2J, which Microsoft has never published.
- App Check Debug lets anyone holding a registered debug token pass App Check. Reference it only in debug builds.

## Packing

    python3 adame/pack.py 27.3     # or 26.6; packages go to output-adame-feed/

Needs the .NET 11 SDK with the Android workload.

`lines/*.json` holds each line's versions. `pack.py` reads upstream's `config.json`, binds only the packages above, and
takes every other dependency from NuGet.org. It fails if a dependency is older than Google asks for, unless the line's
`belowGoogleMinimum` allows it. Every push packs and checks both lines and keeps them as build artifacts.

## Publishing

NuGet.org versions can't be replaced or deleted, so raise `suffix` in both `lines/*.json` files for every release. Then
tag the commit with that suffix and push the tag:

    git tag adame-preview.1
    git push fork adame-preview.1

The workflow packs and checks that commit, then waits for approval in the `nuget-release` environment. Test the run's
`release` artifact, then approve: those exact files are uploaded. If an upload stops halfway, rerun only the failed job.

One-time setup:

- GitHub: an environment named `nuget-release` with a required reviewer, limited to `adame-*` tags, with the variable
  `NUGET_USER` set to the NuGet.org user name. Without it GitHub creates an environment that needs no approval.
- NuGet.org: a trusted publishing policy for this repository, workflow file `adame-pack.yml`, environment `nuget-release`.

## Working with upstream

`main` only mirrors upstream. On `adame/firestore-packages`:

- Names, versions, branding and packing are only in this folder and `.github/workflows/adame-pack.yml`. Don't edit
  upstream's `config.json`, templates or build files: `pack.py` adjusts the generated projects instead.
- Binding fixes under `source/` each start on their own `upstream-fix/*` branch from upstream's `main`, then get merged here.
- [#1564](https://github.com/dotnet/android-libraries/pull/1564) is merged for its binding metadata, keeping main's `config.json`.

To take upstream's updates, then pack both lines to check them:

    git fetch upstream
    git merge upstream/main

If a file from #1564 or an `upstream-fix/*` branch conflicts because upstream has accepted that change, take upstream's version.

To send a fix upstream, open the pull request from its `upstream-fix/*` branch, never from this one. For a new fix:

    git switch -c upstream-fix/<name> upstream/main
    # commit the fix, following upstream's own contribution steps
    git switch adame/firestore-packages
    git merge --no-ff upstream-fix/<name>
