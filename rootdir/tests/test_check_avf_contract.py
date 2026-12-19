#!/usr/bin/env python3
# Author: kelexine <https://github.com/kelexine>
# SPDX-License-Identifier: Apache-2.0
"""Tests for check_avf_contract."""
import contextlib
import io
import pathlib
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import check_avf_contract as cac  # noqa: E402

REAL_ROOT = pathlib.Path(__file__).resolve().parents[2]
INHERIT_LINE = f"$(call inherit-product, {cac.INHERIT_PATH})"


class LogicalLineTests(unittest.TestCase):
    def test_continuations_are_joined(self):
        text = "A := one \\\n    two \\\n    three\nB := x\n"
        self.assertEqual(cac.logical_lines(text), [(1, "A := one two three"), (4, "B := x")])

    def test_comments_and_blanks_are_dropped(self):
        text = "# only a comment\n\nA := 1  # trailing\n"
        self.assertEqual(cac.logical_lines(text), [(3, "A := 1")])

    def test_trailing_continuation_at_eof_is_kept(self):
        self.assertEqual(cac.logical_lines("A := 1 \\\n"), [(1, "A := 1")])


class ContractTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = pathlib.Path(self._tmp.name) / "dt"
        self.root.mkdir()
        for name in (cac.DEVICE_MK, cac.BOARD_CONFIG):
            shutil.copy2(REAL_ROOT / name, self.root / name)

    def tearDown(self):
        self._tmp.cleanup()

    def mutate(self, rel, old, new):
        path = self.root / rel
        text = path.read_text()
        self.assertIn(old, text, f"mutation anchor missing in {rel}")
        path.write_text(text.replace(old, new, 1))

    def append(self, rel, extra):
        path = self.root / rel
        path.write_text(path.read_text() + extra)

    def assertCaught(self, fragment):
        errors = cac.check_all(self.root)
        self.assertTrue(any(fragment in e for e in errors),
                        f"expected an error containing {fragment!r}, got {errors}")

    def test_real_tree_is_clean(self):
        self.assertEqual(cac.check_all(self.root), [])

    def test_missing_inherit_is_rejected(self):
        self.mutate(cac.DEVICE_MK, INHERIT_LINE, "")
        self.assertCaught("does not inherit")

    def test_commented_inherit_is_rejected(self):
        self.mutate(cac.DEVICE_MK, INHERIT_LINE, "# " + INHERIT_LINE)
        self.assertCaught("does not inherit")

    def test_wrong_inherit_path_is_rejected(self):
        self.mutate(cac.DEVICE_MK, cac.INHERIT_PATH, "packages/modules/Virtualization/other.mk")
        self.assertCaught("does not inherit")

    def test_attestation_flag_removed_is_rejected(self):
        self.mutate(cac.DEVICE_MK, f"{cac.ATTESTATION_VAR} := true", "")
        self.assertCaught(cac.ATTESTATION_VAR)

    def test_attestation_flag_false_is_rejected(self):
        self.mutate(cac.DEVICE_MK, f"{cac.ATTESTATION_VAR} := true",
                    f"{cac.ATTESTATION_VAR} := false")
        self.assertCaught("must be 'true'")

    def test_standalone_terminal_app_is_rejected(self):
        self.append(cac.DEVICE_MK, "\nPRODUCT_PACKAGES += \\\n    VmTerminalApp\n")
        self.assertCaught("bundled in com.android.virt")

    def test_terminal_app_mentioned_in_comment_is_fine(self):
        self.append(cac.DEVICE_MK, "\n# VmTerminalApp is bundled in the apex\n")
        self.assertEqual(cac.check_all(self.root), [])

    def test_missing_vm_supported_is_rejected(self):
        self.mutate(cac.BOARD_CONFIG, f"BOARD_KERNEL_CMDLINE += {cac.VM_SUPPORTED_KEY}=1\n", "")
        self.assertCaught(f"missing {cac.VM_SUPPORTED_KEY}=1")

    def test_vm_supported_zero_is_rejected(self):
        self.mutate(cac.BOARD_CONFIG, f"{cac.VM_SUPPORTED_KEY}=1", f"{cac.VM_SUPPORTED_KEY}=0")
        self.assertCaught("must be 1")

    def test_later_override_to_zero_is_rejected(self):
        self.append(cac.BOARD_CONFIG, f"\nBOARD_KERNEL_CMDLINE += {cac.VM_SUPPORTED_KEY}=0\n")
        self.assertCaught("must be 1")

    def test_empty_hypervisor_version_is_rejected(self):
        self.mutate(cac.BOARD_CONFIG, f"{cac.HYP_VERSION_KEY}=kvm.arm-protected",
                    f"{cac.HYP_VERSION_KEY}=")
        self.assertCaught(cac.HYP_VERSION_KEY)

    def test_reassigning_cmdline_drops_earlier_args(self):
        self.append(cac.BOARD_CONFIG, "\nBOARD_KERNEL_CMDLINE := bootopt=64S3,32N2,64N2\n")
        self.assertCaught(f"missing {cac.VM_SUPPORTED_KEY}=1")

    def test_cmdline_split_with_continuation_is_accepted(self):
        self.mutate(cac.BOARD_CONFIG, f"BOARD_KERNEL_CMDLINE += {cac.VM_SUPPORTED_KEY}=1\n",
                    f"BOARD_KERNEL_CMDLINE += \\\n    {cac.VM_SUPPORTED_KEY}=1\n")
        self.assertEqual(cac.check_all(self.root), [])

    def test_missing_files_report_instead_of_crashing(self):
        (self.root / cac.DEVICE_MK).unlink()
        (self.root / cac.BOARD_CONFIG).unlink()
        errors = cac.check_all(self.root)
        self.assertEqual(len(errors), 2)
        self.assertTrue(all("file not found" in e for e in errors))

    def test_non_utf8_file_reports_instead_of_crashing(self):
        (self.root / cac.DEVICE_MK).write_bytes(b"\xff\xfe\x00bad")
        self.assertCaught("unreadable")


class CliTests(unittest.TestCase):
    def test_main_returns_zero_on_real_tree(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(cac.main(["prog", str(REAL_ROOT)]), 0)
        self.assertIn("OK", out.getvalue())

    def test_main_returns_one_on_empty_tree(self):
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(cac.main(["prog", tmp]), 1)


if __name__ == "__main__":
    unittest.main()
