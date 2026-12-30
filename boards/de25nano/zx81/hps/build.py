#!/usr/bin/env python3
"""Source capture and RAM/tape adaptations of the DE25 HPS ZX81 computer.

hps/min_build.py builds the standard computer from these; hps/sim.py and the
client proof simulate the computer design in this folder.
"""
from __future__ import annotations

import ast
import hashlib
import importlib.util
from pathlib import Path
import subprocess
import xml.etree.ElementTree as ET

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[5]
BOARD = "sources/misteross/boards/de25nano/"
LOCAL = ("build.py", "board.v", "clocks.sdc", "integrate.tcl",
         "fes_de25_computer.v", "fes_de25_computer_hw.tcl", "tape_store.v", "video.v",
         "generated/fes_de25_computer.hpp", "generated/fes_computer.vh")
SHARED = ("fes_computer_mailbox.v", "fes_de25_computer_transport.v", "generated/fes_de25_computer.vh")
CORE_FILES = ("zx81_machine.sv", "zx81_machine_clock.v", "zx81_dpram.v",
              "zx81_model.vh", "zx81_bus_pack.vh", "zx81_keyboard.v",
              "zx81_tape_store.v", "fes_zx81_core.v", "top.v")
SHARED_CORE_FILES = frozenset(("zx81_machine_clock.v", "fes_zx81_core.v", "top.v"))


def core_source_path(name):
    if name in SHARED_CORE_FILES:
        return BOARD + "zx81/rtl/" + {"top.v": "zx81_top.v"}.get(name, name)
    return "sources/misteross/cores/fes-zx81/rtl/" + name


def sha(data): return hashlib.sha256(data).hexdigest()


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


ZX81 = load(HERE.parent / "build.py", "de25_computer_zx81_helpers")
retarget_ram = ZX81.retarget_ram


def retarget_tape(source, replacement=None):
    if replacement is None:
        replacement = (HERE / "tape_store.v").read_bytes()
    marker = b"\n`else\n"
    prefix, boundary, native = replacement.partition(marker)
    if (not boundary or prefix.count(b'`ifdef') != 1 or prefix.count(b'`endif') != 0 or
            native != source + b"`endif\n"):
        raise ValueError("ZX81 tape RAM adaptation contract changed")
    return replacement, {"source_sha256": sha(source), "derived_sha256": sha(replacement),
                         "adapter": "explicit even/odd M20K banks; unchanged native branch"}


def identity():
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    dirty = subprocess.check_output(["git", "status", "--porcelain", "--untracked-files=normal"], cwd=ROOT, text=True)
    return {"base_revision" if dirty else "fes_revision": revision,
            "source_classification": "working-copy-diagnostic" if dirty else "committed"}


def capture(revision=None):
    def read(path):
        return (ROOT / path).read_bytes() if revision is None else subprocess.check_output(
            ["git", "show", revision + ":" + path], cwd=ROOT)
    hps_path = BOARD + "hps/build.py"
    hps_source = read(hps_path)
    declarations = [n.value for n in ast.parse(hps_source).body if isinstance(n, ast.Assign)
                    and any(isinstance(t, ast.Name) and t.id == "SOURCES" for t in n.targets)]
    if len(declarations) != 1: raise ValueError("HPS source closure declaration changed")
    names = ast.literal_eval(declarations[0])
    if not isinstance(names, tuple) or any(not isinstance(n, str) or Path(n).is_absolute()
            or ".." in Path(n).parts for n in names): raise ValueError("unsafe HPS source closure")
    paths = {BOARD + "hps/" + n for n in names} | {BOARD + "build.py", BOARD + "zx81/build.py",
        BOARD + "display/build.py", BOARD + "display/vendor.lock.toml"}
    paths |= {BOARD + "zx81/hps/" + n for n in LOCAL}
    paths |= {core_source_path(n) for n in CORE_FILES}
    firmware = load(HERE.parent / 'firmware.py', 'de25_computer_firmware_inputs')
    paths |= {p.relative_to(ROOT).as_posix() for p in firmware.source_paths(revision)}
    paths |= {"sources/misteross/cores/fes-common/rtl/z80/" + n + ".sv" for n in
              ("fes_z80_alu", "fes_z80_engine", "fes_z80_bus", "fes_z80_nmos")}
    paths |= {BOARD + "shared-rtl/" + n for n in SHARED}
    return {p: hps_source if p == hps_path else read(p) for p in sorted(paths)}
