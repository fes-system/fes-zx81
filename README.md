# fes-zx81

The ZX81 core family for [FES](https://github.com/fes-system/fes): one core,
`fes.zx81`, for the DE10-Nano and the DE25-Nano. It runs as a Sinclair ZX81, a
Sinclair ZX80, a Timex Sinclair 1000 or a Timex Sinclair 1500.

| Directory | Contents |
| --- | --- |
| `cores/fes-zx81` | The machine, its expansion carts, the open ROMs, its tests and its toolchain locks |
| `boards/de25nano/zx81` | The DE25-Nano layer and its HDMI+PR shell persona |
| `boards/de25nano/producers` | The DE25 package producer |
| `scripts`, `tests` | Build, simulation, diagnostic and test scripts |
| `fes` | What fes needs to build and test this family (`core.toml`, `core.mk`) |

This is a native core family repository, cut from fes-system/fes with its
history. Its layout, its `fes/core.toml` contract and how fes builds it are
described in
[native core family repositories](https://github.com/fes-system/fes/blob/main/docs/native-core-repos.md).

No Sinclair or Timex ROM is part of this repository or a package: the kit links
the selected firmware in when a core is downloaded. The two open ROMs, for the
ZX81 and the ZX80, are original code written for FES.

Licence: GPL-3.0-or-later, the same as fes ([LICENSE](LICENSE)). Files with
their own SPDX line keep that licence.
