# DE25-Nano ZX81

The shipped DE25 ZX81 is the HPS standard computer in [`hps/`](hps/README.md):
`hps/min_build.py` builds it on fes's own DE25 board files through the shared
scanout builder, and `../producers/build_zx81_package.py` packages it.

This folder also holds what that build and its simulations share:

- `build.py`: the Agilex 5 / M20K adaptation of `zx81_dpram.v`.
- `firmware.py`: the first-party ZX81 OpenROM assembly.
- `audio_review.py`: the reviewed audio sources of the standard design.
- `hdmi_pr_persona/`: the ZX81's HDMI partial-reconfiguration persona.
- `rtl/`: the standard design's ZX81 core wrapper and raw capture.

The FPGA-only JTAG bring-up design that used to live here read Terasic's
board files directly and was removed when the family moved to fes's own
board files. Git history keeps it.
