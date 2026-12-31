"""Source and RTL guards for the HPS ZX81 computer and its standard build."""
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import tempfile
import unittest
from unittest import mock
import xml.etree.ElementTree as ET

HERE = Path(__file__).resolve().parent
SPEC = importlib.util.spec_from_file_location("de25_hps_zx81_builder", HERE / "build.py")
B = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(B)
MIN_SPEC = importlib.util.spec_from_file_location("de25_hps_zx81_min_builder", HERE / "min_build.py")
MB = importlib.util.module_from_spec(MIN_SPEC)
MIN_SPEC.loader.exec_module(MB)
HPS = B.load(HERE.parents[1] / "hps/build.py", "de25_hps_zx81_test_helpers")


# Where these files were when the 2026-10-29 records were made.
RECORDED = B.BOARD + "zx81-hps/"


def mif_bytes(source):
    text = re.sub(r"--[^\n]*", "", source)
    text = re.sub(r"%.*?%", "", text, flags=re.S)
    if not re.search(r"WIDTH\s*=\s*8\s*;", text, re.I):
        raise ValueError("firmware MIF width is not 8")
    radices = {"HEX": 16, "UNS": 10, "DEC": 10, "BIN": 2}
    address_radix = radices[re.search(r"ADDRESS_RADIX\s*=\s*(\w+)\s*;", text, re.I)[1].upper()]
    data_radix = radices[re.search(r"DATA_RADIX\s*=\s*(\w+)\s*;", text, re.I)[1].upper()]
    content = re.search(r"CONTENT\s+BEGIN(.*?)END\s*;", text, re.S | re.I)
    if content is None:
        raise ValueError("firmware MIF content is missing")
    words = {}
    for record in content[1].split(';'):
        if not record.strip(): continue
        target, data = record.split(':')
        values = [int(word, data_radix) for word in data.split()]
        interval = re.fullmatch(r"\s*\[([0-9a-fA-F]+)\.\.([0-9a-fA-F]+)\]\s*", target)
        if interval:
            if len(values) != 1: raise ValueError("unsupported MIF range")
            addresses = range(int(interval[1], address_radix), int(interval[2], address_radix) + 1)
            values = values * len(addresses)
        else:
            start = int(target, address_radix)
            addresses = range(start, start + len(values))
        for address, value in zip(addresses, values):
            if address in words or not 0 <= value <= 255: raise ValueError("duplicate or invalid firmware byte")
            words[address] = value
    return bytes(words[address] for address in range(8192))


class HpsZX81BuildTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="fes-de25-zx81-hps-build-test-")
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)

    def test_tape_ram_adaptation_preserves_the_entire_native_branch(self):
        source = B.ROOT / "sources/misteross/cores/fes-zx81/rtl/zx81_tape_store.v"
        original = source.read_bytes()
        replacement = (B.HERE / "tape_store.v").read_bytes()
        adapted, record = B.retarget_tape(original)
        self.assertEqual(adapted, replacement)
        self.assertEqual(adapted.partition(b"\n`else\n")[2], original + b"`endif\n")
        self.assertEqual(record["source_sha256"], hashlib.sha256(original).hexdigest())
        self.assertEqual(record["derived_sha256"], hashlib.sha256(adapted).hexdigest())
        for changed in (original + b"\n", original.replace(b"read_data", b"different_data")):
            with self.assertRaisesRegex(ValueError, "adaptation contract changed"):
                B.retarget_tape(changed)
        with self.assertRaisesRegex(ValueError, "adaptation contract changed"):
            B.retarget_tape(original, replacement + b"\n`else\n")

    def test_standard_firmware_uses_captured_openrom_and_guards_reachable_window(self):
        output = MB.prepare_standard_component(self.root / "component")
        mif = (output / "zx8x.mif").read_bytes()
        assembled = output.parent / "firmware/assembled"
        zx81 = (assembled / "zx81-openrom.bin").read_bytes()
        self.assertEqual(mif_bytes(mif.decode()), zx81)
        # A ZX80 runs the bank above the ZX81's.
        rows = mif.decode().partition("CONTENT BEGIN\n")[2].splitlines()[8192:12288]
        self.assertEqual(bytes(int(row.split(":")[1].strip(" ;"), 16) for row in rows),
                         (assembled / "zx80-openrom.bin").read_bytes())
        self.assertIn(b"DEPTH = 16384;", mif)
        self.assertIn(b"3FFF: FF;", mif)
        sources = MB.capture_standard()
        machine = "sources/misteross/cores/fes-zx81/rtl/zx81_machine.sv"
        sources[machine] = sources[machine].replace(b"= {zx80, rom_address}", b"= {1'b1, rom_address}")
        with mock.patch.object(MB, "capture_standard", return_value=sources):
            with self.assertRaisesRegex(ValueError, "reachable firmware window"):
                MB.prepare_standard_component(self.root / "wrong-window")

    def test_capture_selects_only_the_owned_board_renderer(self):
        sources = B.capture()
        self.assertIn(B.BOARD + "zx81/hps/video.v", sources)
        self.assertNotIn("sources/misteross/cores/fes-zx81/rtl/zx81_video_720p.v", sources)
        definition = sources[B.BOARD + "zx81/hps/fes_de25_computer_hw.tcl"].decode()
        self.assertIn("add_fileset_file video.v VERILOG PATH video.v", definition)
        self.assertNotIn("zx81_video_720p_de25", definition)

    def test_capture_contains_current_mailbox_machine_hid_tape_and_generated_consumers(self):
        sources = B.capture()
        required = {
            *["sources/misteross/cores/fes-zx81/rtl/" + name for name in
              ("zx81_keyboard.v", "zx81_tape_store.v")],
            *[B.core_source_path(name) for name in B.SHARED_CORE_FILES],
            *[B.BOARD + "zx81/hps/generated/" + name for name in
              ("fes_de25_computer.hpp", "fes_computer.vh")],
            *[B.BOARD + "shared-rtl/" + name for name in B.SHARED],
        }
        self.assertTrue(required <= sources.keys())
        self.assertNotIn("sources/misteross/cores/fes-zx81/rtl/fes_computer_gp.v", sources)
        for name in required:
            self.assertEqual(sources[name], (B.ROOT / name).read_bytes())

    def test_hdmi_readiness_has_registered_sources_and_only_first_stage_cuts(self):
        files = B.capture()
        sdc = files[B.BOARD + "zx81/hps/clocks.sdc"].decode()
        board = files[B.BOARD + "zx81/hps/board.v"].decode()
        self.assertIn("reg video_ready_source", board)
        self.assertIn("assign video_ready = video_ready_source;", board)
        self.assertIn("{fes_video_inst|hdmi_config|READY} {fes_video_inst|hdmi_ready_sync[0]} {fes_video_inst|hdmi_ready_sync[1]}", sdc)
        self.assertIn("{fes_video_inst|video_ready_source} {soc_inst|subsys_periph|fes_computer|fes_computer|transport|video_ready_sync[0]}", sdc)
        self.assertIn('"${ready_stage0}|D"', sdc)
        self.assertIn("set_false_path -from $ready_source_reg -to $ready_stage0_d", sdc)
        self.assertIn('if {[get_collection_size $ready_nodes] != 1}', sdc)
        self.assertNotIn("set_false_path -to $ready_stage1_reg", sdc)
        self.assertNotIn("set_clock_groups", sdc)

    def test_readiness_and_visibility_cut_only_registered_first_stage_data(self):
        sdc = B.capture()[B.BOARD + "zx81/hps/clocks.sdc"].decode()
        self.assertIn("{soc_inst|subsys_periph|fes_computer|fes_computer|pixel_transport_ready_sync[0]|D}", sdc)
        self.assertIn("set_false_path -to $computer_pixel_ready_stage0_d", sdc)
        self.assertNotIn("pixel_transport_reset_release", sdc)
        self.assertIn("shared renderer reset release", sdc)
        computer = B.capture()[B.BOARD + "zx81/hps/fes_de25_computer.v"].decode()
        video = B.capture()[B.BOARD + "zx81/hps/video.v"].decode()
        self.assertNotIn("pixel_transport_reset_release", computer)
        self.assertIn(".pixel_reset_n(pixel_transport_reset_n)", computer)
        self.assertIn("posedge pixel_clk or negedge pixel_transport_reset_n", computer)
        self.assertIn("assign pixel_reset_n = pix_release[1];", video)
        self.assertIn("Stage-to-stage paths and both generated clocks stay timed", sdc)
        for source, destination in (("visible_allow", "visible_sync"),
                                    ("visibility_epoch", "visibility_epoch_sync"),
                                    ("visibility_ack", "visibility_ack_sync"),
                                    ("hdmi_active", "active_sync")):
            self.assertIn("{fes_video_inst|" + source + "} {fes_video_inst|" +
                          destination + "[0]} {fes_video_inst|" + destination + "[1]}", sdc)
        self.assertIn('"${visibility_stage0}|D"', sdc)
        self.assertIn("set_false_path -from $visibility_source_reg -to $visibility_stage0_d", sdc)
        self.assertIn('if {[get_collection_size $visibility_nodes] != 1}', sdc)
        self.assertNotIn("set_false_path -to $visibility_stage1_reg", sdc)
        self.assertNotIn("fes_video_inst|pixel_reset", sdc)
        self.assertNotIn("transport_ready_meta", sdc)
        self.assertNotIn("set_clock_groups", sdc)

    def test_hdmi_video_outputs_are_registered_and_constrained(self):
        sources = B.capture()
        board = sources[B.BOARD + "zx81/hps/board.v"].decode()
        self.assertIn("output reg HDMI_TX_DE, HDMI_TX_HS, HDMI_TX_VS", board)
        self.assertIn("output reg [23:0] HDMI_TX_D", board)
        for signal in ("HDMI_TX_D", "HDMI_TX_DE", "HDMI_TX_HS", "HDMI_TX_VS"):
            self.assertIn(signal + " <=", board)
            self.assertNotIn("assign " + signal + " =", board)
        sdc = sources[B.BOARD + "zx81/hps/clocks.sdc"].decode()
        self.assertIn("create_generated_clock -name HDMI_TX_CLK", sdc)
        self.assertIn("-master_clock {fes_video_inst|video_clock|iopll_0_outclk0} -divide_by 1", sdc)
        self.assertIn("if {[get_collection_size $hdmi_pixel_clock_source] != 1}", sdc)
        self.assertIn("set_output_delay -clock HDMI_TX_CLK -max 1.000", sdc)
        self.assertIn("set_output_delay -clock HDMI_TX_CLK -min -0.700", sdc)
        self.assertIn("setup tVSU >= 1.0 ns and hold tVHLD >= 0.7 ns", sdc)

    def test_frame_ownership_constraints_and_reset_pin_counts_match_rtl(self):
        sdc = B.capture()[B.BOARD + "zx81/hps/clocks.sdc"].decode()
        self.assertIn("if {$computer_clear_count != 2}", sdc)
        self.assertIn("request {*|video|request} {*|video|request_sync[0]}", sdc)
        self.assertIn("acknowledge {*|video|acknowledge} {*|video|acknowledge_sync[0]}", sdc)
        self.assertIn("if {[get_collection_size $owner_rows_source] != 9 || [get_collection_size $owner_rows_sink] != 9}", sdc)
        self.assertIn("if {[get_collection_size $owner_reset_pins] != 4}", sdc)
        self.assertIn("sys_release*|aclr", sdc)
        self.assertIn("pix_release*|aclr", sdc)
        self.assertNotIn("set_clock_groups", sdc)

    def test_historical_quartus_report_is_not_presented_as_current_head_evidence(self):
        record = B.ROOT / "sources/misteross/docs/validation/2026-10-29-de25-zx81-hps"
        producer_inputs = json.loads((record / "compiled-5a7382c4b5/reports/inputs.json").read_text())
        selected = producer_inputs["functional_snapshot_sha256"]
        drifted = {
            name for name, recorded in selected.items()
            if not (B.ROOT / name).is_file() or
            hashlib.sha256((B.ROOT / name).read_bytes()).hexdigest() != recorded
        }
        self.assertTrue({
            RECORDED + "board.v",
            RECORDED + "clocks.sdc",
            RECORDED + "fes_de25_computer.v",
        } <= drifted)
        report = " ".join((record / "README.md").read_text().split())
        self.assertIn("**Evidence status:** historical producer", report)
        self.assertIn("not compiled from the current branch", report)
        self.assertIn("not valid for SRAM testing the current source", report)
        self.assertIn("does not validate the current HPS or scanout false-path selectors", report)
        self.assertNotIn("Later evidence commits do not change the producer's 41 selected input files", report)
        manifest = record / "SHA256SUMS"
        for line in manifest.read_text().splitlines():
            digest, name = line.split("  ", 1)
            self.assertEqual(hashlib.sha256((record / name).read_bytes()).hexdigest(), digest, name)

    def test_simulation_receipts_are_scoped_to_historical_sources(self):
        record = B.ROOT / "sources/misteross/docs/validation/2026-10-29-de25-zx81-hps/simulation"
        source_head = "d715651b4171da7a69fa0d896dc1bd67168dd064"
        reference = "786e6383b32617af8baeb32e9de6cf99231a19f9"
        reference_leaf = "26ce1e51454000f2762045cc442fbbae881404a98b94334eea8ba11e43a9ad0a"
        leaf_path = B.BOARD + "zx81/hps/fes_de25_computer.v"
        self.assertNotEqual(hashlib.sha256((B.ROOT / leaf_path).read_bytes()).hexdigest(), reference_leaf)

        inputs = json.loads((record / "input-hashes.json").read_text())
        self.assertEqual(inputs["reference_commit"], reference)
        self.assertIn(source_head, inputs["source_scope"])
        self.assertNotIn("functional_current_sources", inputs)
        recorded = inputs["functional_reference_sources"]
        self.assertEqual(len(recorded), 22)
        drifted = {
            item["path"] for item in recorded
            if not (B.ROOT / item["path"]).is_file() or
            hashlib.sha256((B.ROOT / item["path"]).read_bytes()).hexdigest() != item["sha256"]
        }
        self.assertTrue({
            RECORDED + "fes_de25_computer.v",
            RECORDED + "computer_tb.cpp",
            RECORDED + "sim.py",
            RECORDED + "build.py",
        } <= drifted)

        report = " ".join((record / "README.md").read_text().split())
        self.assertIn(f"PR #1232 source head `{source_head}`", report)
        self.assertIn("18 of those 22 files still matched", report)
        self.assertIn("does not exercise the current leaf", report)
        self.assertNotIn("22 matching current input files", report)
        for changed_name in ("fes_de25_computer.v", "computer_tb.cpp", "sim.py", "build.py"):
            self.assertIn(f"`{changed_name}`", report)

        leaf_binding = json.loads((record / "leaf-build-id-binding.json").read_text())
        self.assertEqual(leaf_binding["guarded_reference_leaf_sha256"], reference_leaf)
        self.assertNotIn("current_leaf_sha256", leaf_binding)
        self.assertIn("not the current PR leaf", leaf_binding["evidence_scope"])
        elaboration = json.loads((record / "default-elaboration-binding.json").read_text())
        self.assertEqual(elaboration["elaborated_reference_leaf_sha256"],
                         leaf_binding["guarded_reference_leaf_sha256"])
        self.assertNotIn("current_leaf_sha256", elaboration)
        self.assertIn("does not describe the current PR leaf", elaboration["evidence_scope"])
        for directory in (record, record / "repair-binding"):
            for line in (directory / "SHA256SUMS").read_text().splitlines():
                digest, name = line.split("  ", 1)
                self.assertEqual(hashlib.sha256((directory / name).read_bytes()).hexdigest(), digest, name)

    def test_selected_revision_capture_reads_git_blobs_instead_of_working_files(self):
        sources = B.capture()
        selected = "b" * 40
        target = "sources/misteross/boards/de25nano/shared-rtl/fes_computer_mailbox.v"
        frozen = dict(sources)
        frozen[target] += b"\n// selected Git blob differs from working file\n"
        calls = []
        def git_blob(command, *, cwd, text=False):
            if command[:2] == ["git", "ls-tree"]:
                self.assertIn(selected, command)
                return ""
            self.assertEqual(command[:2], ["git", "show"])
            self.assertEqual(cwd, B.ROOT)
            self.assertTrue(command[2].startswith(selected + ":"))
            path = command[2][len(selected) + 1:]
            calls.append(path)
            return frozen[path]
        with mock.patch.object(B.subprocess, "check_output", side_effect=git_blob):
            captured = B.capture(selected)
        self.assertEqual(captured, frozen)
        self.assertEqual(set(calls), sources.keys())
        self.assertEqual(len(calls), len(sources))
        self.assertNotEqual(captured[target], (B.ROOT / target).read_bytes())

    def linux_fixture(self, order="HPS FIRST"):
        directory = self.root / "hps"
        project = directory / "project"
        boot = project / "software/u-boot/spl/u-boot-spl-dtb.hex"
        boot.parent.mkdir(parents=True)
        boot.write_bytes(b"locked-vendor-loader-fixture")
        (project / "golden_top.qsf").write_text(
            f'set_global_assignment -name HPS_INITIALIZATION "{order}"\n')
        (directory / "inputs.json").write_text(json.dumps({
            "fes_revision": "a" * 40,
            "computer": {"hps_initialization": order, "build_id": "b" * 32}}))
        artifact = project / "fixture.sof"
        artifact.write_bytes(b"synthetic-not-a-bitstream")
        return directory, project, artifact

    def pll(self, name="pixel", rate=74250000, m=297, n=5, c=40):
        folder = self.root / name
        folder.mkdir(exist_ok=True)
        xml = folder / (name + ".xml")
        xml.write_text(f'<system><perimeter><interface name="outclk0">'
                       f'<property name="clockRate" value="{rate}"/></interface></perimeter>'
                       '<entity><parameter name="gui_actual_phase_shift0" value="0"/>'
                       '<parameter name="gui_actual_duty_cycle0" value="50"/></entity></system>')
        hdl = folder / "altera_iopll_2110/synth/atom.v"
        hdl.parent.mkdir(parents=True, exist_ok=True)
        parameters = {"fb_clk_m_div": m, "ref_clk_n_div": n, "out_clk_0_c_div": c,
                      "fb_clk_fractional_div_num": 1, "fb_clk_fractional_div_den": 1,
                      "fb_clk_fractional_div_value": 1}
        hdl.write_text("\n".join(f".{key}({value})" for key, value in parameters.items()) +
                       f"\n.out_clk_0_freq(36'd{rate})\n")
        return folder, xml, hdl

    def sopc(self):
        project = self.root / "project"
        (self.root / "inputs.json").write_text("{}\n")
        handoff = project / "qsys_top/qsys_top.sopcinfo"
        handoff.parent.mkdir(parents=True, exist_ok=True)
        definition_path = project / "fes_mailbox/generated/fes_de25_computer.vh"
        definition_path.parent.mkdir(parents=True, exist_ok=True)
        definition_path.write_bytes((HERE.parents[1] / "shared-rtl/generated/fes_de25_computer.vh").read_bytes())
        root = ET.Element("Ensemble")
        module = ET.SubElement(root, "module", {"path": "subsys_periph.fes_computer", "kind": "fes_de25_computer", "version": "1.1"})
        definition = ET.Element("component")
        boundary = ET.SubElement(ET.SubElement(definition, "boundary"), "interfaces")
        point = ET.SubElement(boundary, "interface")
        ET.SubElement(point, "name").text = "avs"
        ports = ET.SubElement(point, "ports")
        for role, direction, width in (("address", "Input", 5), ("read", "Input", 1), ("write", "Input", 1),
                ("byteenable", "Input", 4), ("writedata", "Input", 32), ("readdata", "Output", 32),
                ("readdatavalid", "Output", 1), ("waitrequest", "Output", 1),
                ("writeresponsevalid", "Output", 1), ("response", "Output", 2)):
            port = ET.SubElement(ports, "port")
            for key, value in (("role", role), ("direction", direction), ("width", str(width))):
                ET.SubElement(port, key).text = value
        item = ET.SubElement(module, "parameter", {"name": "componentDefinition"})
        ET.SubElement(item, "value").text = ET.tostring(definition, encoding="unicode")
        mapping = ET.Element("address-map")
        for name, start, span in (("sysid.control_slave", 0x10000, 8), ("fes_mailbox.avs", 0x100a0, 32),
                                  ("fes_ddr_probe.avs", 0x10100, 128), ("fes_computer.avs", 0x10300, 32)):
            ET.SubElement(mapping, "slave", {"name": "subsys_periph." + name, "start": hex(start), "end": hex(start + span)})
        connections = (
            ("avalon", "subsys_periph_pb_cpu_0.m0", "subsys_periph_fes_computer.avs", {"baseAddress": "0x10300"}),
            ("clock", "subsys_periph_periph_clk.out_clk", "subsys_periph_fes_computer.clk", {"clockRateSysInfo": "100000000"}),
            ("reset", "subsys_periph_periph_rst_in.out_reset", "subsys_periph_fes_computer.reset", {}),
            ("clock", "subsys_periph_fes_computer_pixel_clk.out_clk", "subsys_periph_fes_computer.pixel_clk", {"clockRateSysInfo": "74250000"}),
            ("avalon", "subsys_hps_agilex_hps.lwhps2fpga", "subsys_periph_pb_cpu_0.s0",
             {"addressMapSysInfo": ET.tostring(mapping, encoding="unicode")}),
        )
        for kind, start, end, parameters in connections:
            connection = ET.SubElement(root, "connection", {"kind": kind, "start": start, "end": end})
            for key, value in parameters.items():
                item = ET.SubElement(connection, "parameter", {"name": key})
                ET.SubElement(item, "value").text = value
        jtag_mapping = ET.fromstring(ET.tostring(mapping, encoding="unicode"))
        for slave in jtag_mapping:
            for address in ("start", "end"):
                slave.set(address, hex(int(slave.get(address), 0) + 0x100000))
        jtag = ET.SubElement(root, "connection", {"kind": "avalon", "start": "subsys_debug_fpga_m.master",
                                                "end": "subsys_periph_pb_cpu_0.s0"})
        for name, value in (("baseAddress", "0x100000"), ("addressMapSysInfo", ET.tostring(jtag_mapping, encoding="unicode"))):
            item = ET.SubElement(jtag, "parameter", {"name": name})
            ET.SubElement(item, "value").text = value
        ET.ElementTree(root).write(handoff)
        return project, handoff, root

    def test_window_reset_guard_matches_the_board_top_fes_writes(self):
        top = MB.machine_board.connect_window_reset((HERE.parents[1] / "hps/golden_top.v").read_text())
        for fragment in MB.WINDOW_RESET_TOP_FRAGMENTS[:4]:
            self.assertEqual(top.count(fragment), 1, fragment)

    def test_min_build_component_and_board_guards(self):
        sources = MB.capture_standard_board()
        for required in (
            MB.BOARD + "zx81/hps/min_build.py",
            MB.BOARD + "zx81/hps/fes_de25_zx81_min_standard.v",
            MB.BOARD + "zx81/hps/fes_de25_zx81_min_standard_hw.tcl",
            MB.BOARD + "zx81/hps/standard-min-clocks.sdc",
            MB.BOARD + "zx81/rtl/fes_zx81_min_core.v",
            MB.BOARD + "zx81/rtl/fes_zx81_raw_capture.v",
            MB.BOARD + "shared-rtl/fes_de25_raw_capture_dyn.v",
            MB.BOARD + "shared-rtl/fes_de25_hps_window_capture.v",
            MB.BOARD + "scanout/fes_de25_min_scanout.v",
            MB.BOARD + "scanout/fes_de25_min_session_display.v",
        ):
            self.assertEqual(sources[required], (B.ROOT / required).read_bytes())
        with self.assertRaisesRegex(ValueError, "does not support static expansion"):
            MB.prepare_standard_board(None, self.root / "min-exp", expansion_socket=True)
        component = MB.prepare_standard_component(self.root / "min")
        for name in ("fes_de25_zx81_min_standard.v", "fes_zx81_raw_capture.v", "fes_machine_model.sv", "zx8x.mif"):
            self.assertTrue((component / name).is_file(), name)
        self.assertFalse((component / "zx81_video_720p_de25.v").exists())


if __name__ == "__main__":
    unittest.main()
