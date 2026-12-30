#!/usr/bin/env python3
"""The DE25 adaptation of the ZX81's dual-port RAM, shared by the HPS standard
build, its simulations and the HDMI persona."""
from __future__ import annotations

import hashlib


def sha(data):
    return hashlib.sha256(data).hexdigest()


def _derive(source, replacements, label):
    result = source
    for before, after, count in replacements:
        if result.count(before) != count:
            raise ValueError(label + " adaptation contract changed")
        result = result.replace(before, after)
    return result, {"source_sha256": sha(source), "derived_sha256": sha(result),
        "changes": [{"before": a.decode(), "after": b.decode(), "count": n} for a, b, n in replacements]}


def retarget_ram(source):
    return _derive(source, ((b'intended_device_family = "Cyclone V"', b'intended_device_family = "Agilex 5"', 1),
        (b'ram_block_type = "M10K"', b'ram_block_type = "M20K"', 1),
        (b'ramstyle = "M10K"', b'ramstyle = "M20K"', 1)), "ZX81 dual-port RAM")

