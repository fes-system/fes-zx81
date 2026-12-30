"""Exercise the ZX81's DE25 RAM adaptation."""
import importlib.util
from pathlib import Path
import unittest

HERE = Path(__file__).resolve().parent
RTL = HERE.parents[2] / "cores/fes-zx81/rtl"
SPEC = importlib.util.spec_from_file_location("de25_zx81_builder", HERE / "build.py")
B = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(B)


class ZX81BuildTests(unittest.TestCase):
    def test_ram_adaptation_is_limited_to_family_and_block_type(self):
        original = (RTL / "zx81_dpram.v").read_bytes()
        derived, record = B.retarget_ram(original)
        expected = original.replace(b'intended_device_family = "Cyclone V"', b'intended_device_family = "Agilex 5"')
        expected = expected.replace(b'"M10K"', b'"M20K"')
        self.assertEqual(derived, expected)
        self.assertEqual(record["derived_sha256"], B.sha(expected))
        with self.assertRaisesRegex(ValueError, "adaptation contract changed"):
            B.retarget_ram(original.replace(b'ram_block_type = "M10K"', b'ram_block_type = "AUTO"'))


if __name__ == "__main__":
    unittest.main()
