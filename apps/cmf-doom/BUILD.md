# Building CMF Doom

Run from this folder on Windows x64 with Python 3.12, pyelftools 0.33, Zig 0.13.0 on PATH and MSVC Rust 1.100.1 with the thumbv7em-none-eabi target and llvm-tools component. Use a separate directory for dependencies.

| Subdirectory under DEPS | Checkout | Revision |
| --- | --- | --- |
| pure | [Daivuk/PureDOOM](https://github.com/Daivuk/PureDOOM) containing PureDOOM.h | 355cfbd16fac119718879239336ee2ea408886bd |
| tinf | [jibsen/tinf](https://github.com/jibsen/tinf) | 57ffa1f1d5e3dde19011b2127bd26d01689b694b |
| sdk | [fmctools/cmf-watch-sdk](https://github.com/fmctools/cmf-watch-sdk) | a4d574b7b13acdff39e9828db6898cd4eedb3dfa |

Replace DEPS with the dependency directory and choose a fresh output path outside the repository.

```powershell
python -B build_app.py --deps DEPS --output "$env:TEMP/CMF Doom.wp2app"
```

The builder downloads the manifest and 40 archive banks from [CMF Arcade](https://dugantada.github.io/CMF-Arcade/). It checks each bank and the pinned SHA-256 of the complete archive before reading game content. It reconstructs the supported IWAD in memory to derive lookup tables and instrument parameters. Game data is still a build input. A local WAD is unnecessary.

The builder adapts the external GPLv2 PureDOOM engine, compiles the C and Rust sources in a temporary directory using Cargo.toml.in, checks the generated table against the hosted format and packs the watch app. It emits only the watch package. This is a standalone build pending integration with FMC tooling.

At first launch the browser transfers all 41 files, including the table, to the watch. See [setup instructions](store.md).
