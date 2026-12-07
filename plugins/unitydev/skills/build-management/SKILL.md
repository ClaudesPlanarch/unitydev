---
name: build-management
description: Unity builds/CI: batchmode, BuildPipeline, IL2CPP stripping, Addressables builds, Test Runner, platform settings.
---
# Builds, tests and CI

Never change build targets, player settings or define symbols unless asked (switching target reimports assets).

## Command line
- Editor path: `ud editor-path`. Batchmode fails while the Editor has the project open (`ud doctor` reports the lock file).
- Run an editor method (compile check, build script): `"<Unity>" -batchmode -nographics -quit -projectPath "<root>" -executeMethod Namespace.Class.Method -logFile - 2>&1 | ud errors -`
- Tests: `"<Unity>" -batchmode -nographics -projectPath "<root>" -runTests -testPlatform EditMode -testResults "<root>/Temp/editmode.xml" -logFile -` (no `-quit` with `-runTests`); PlayMode via `-testPlatform PlayMode`. Report only failed test names and messages from the XML.
- Switch target on load with `-buildTarget <StandaloneWindows64|StandaloneOSX|StandaloneLinux64|Android|iOS|WebGL>`.

## Build scripts
- `BuildPipeline.BuildPlayer(new BuildPlayerOptions { scenes, locationPathName, target, options })` in an Editor class; fail CI when `report.summary.result != BuildResult.Succeeded`.
- Unity 6 Build Profiles are assets with per-profile settings; check the manual for the exact editor version before scripting profile switches.
- Scripting defines per target: `PlayerSettings.SetScriptingDefineSymbols(NamedBuildTarget.X, ...)` (2021.2+).
- Versioning from CI: `PlayerSettings.bundleVersion`, `PlayerSettings.Android.bundleVersionCode`, `PlayerSettings.iOS.buildNumber`.

## IL2CPP and stripping
IL2CPP is required for iOS, WebGL and consoles. Managed stripping level vs reflection: protect types with `link.xml` or `[Preserve]`; AOT problems with generic virtual methods and runtime-created generics. Use the build report (Editor.log or `BuildReport`) for size analysis.

## Addressables
Build content before the player (`AddressableAssetSettings.BuildPlayerContent()` or the "build Addressables on player build" setting); remote catalogs and content-update builds for patches; run Analyze rules for duplicates.

## Platform checklist
- Android: min/target API levels, ARM64, keystore passwords from CI secrets (never committed or stored in memory).
- iOS: signing in Xcode/CI, device capabilities, privacy usage strings.
- WebGL: compression format with matching server headers (or Decompression Fallback), memory size, no threads by default.
- PC: graphics APIs, fullscreen mode, resolution dialog.
- Consoles: platform packages and holder requirements (NDA).

## CI
Unity license activation via CI secrets; cache `Library/` between runs; GameCI (open-source GitHub Actions for Unity) is a common choice. Run EditMode tests on every push and PlayMode/builds on main.
