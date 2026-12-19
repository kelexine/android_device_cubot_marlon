#!/usr/bin/env python3
# Author: kelexine <https://github.com/kelexine>
# SPDX-License-Identifier: Apache-2.0
"""Contract checks for AVF enablement (device.mk and BoardConfig.mk)."""
from __future__ import annotations

import pathlib
import re
import sys
from typing import Iterable

INHERIT_PATH = "packages/modules/Virtualization/build/apex/product_packages.mk"
ATTESTATION_VAR = "PRODUCT_AVF_REMOTE_ATTESTATION_DISABLED"
CMDLINE_VAR = "BOARD_KERNEL_CMDLINE"
VM_SUPPORTED_KEY = "androidboot.hypervisor.vm.supported"
HYP_VERSION_KEY = "androidboot.hypervisor.version"
TERMINAL_APP = "VmTerminalApp"

DEVICE_MK = "device.mk"
BOARD_CONFIG = "BoardConfig.mk"

_ASSIGN_RE = re.compile(r"^\s*([A-Za-z_][A-Za-z0-9_.]*)\s*(:=|\?=|\+=|=)\s*(.*)$")
_INHERIT_RE = re.compile(
    r"^\s*\$\(call\s+inherit-product(?:-if-exists)?\s*,\s*(?P<path>[^)]*?)\s*\)\s*$"
)


def logical_lines(text: str) -> list[tuple[int, str]]:
    """Join backslash continuations and strip comments."""
    result: list[tuple[int, str]] = []
    buffer: list[str] = []
    start = 0
    for number, raw in enumerate(text.splitlines(), start=1):
        line = raw.split("#", 1)[0].rstrip()
        if not buffer:
            start = number
        if line.endswith("\\"):
            buffer.append(line[:-1].strip())
            continue
        buffer.append(line.strip())
        joined = " ".join(part for part in buffer if part).strip()
        buffer = []
        if joined:
            result.append((start, joined))
    if buffer:
        joined = " ".join(part for part in buffer if part).strip()
        if joined:
            result.append((start, joined))
    return result


def _read(root: pathlib.Path, rel: str, errors: list[str]) -> list[tuple[int, str]] | None:
    path = root / rel
    try:
        return logical_lines(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        errors.append(f"{rel}: file not found")
    except (OSError, UnicodeDecodeError) as exc:
        errors.append(f"{rel}: unreadable ({exc})")
    return None


def _assignments(lines: Iterable[tuple[int, str]], var: str) -> list[tuple[int, str, str]]:
    found = []
    for number, content in lines:
        match = _ASSIGN_RE.match(content)
        if match and match.group(1) == var:
            found.append((number, match.group(2), match.group(3).strip()))
    return found


def check_inherit(lines: list[tuple[int, str]]) -> list[str]:
    for _, content in lines:
        match = _INHERIT_RE.match(content)
        if match and match.group("path") == INHERIT_PATH:
            return []
    return [
        f"{DEVICE_MK}: does not inherit {INHERIT_PATH}; PRODUCT_AVF_ENABLED stays "
        "unset and com.android.virt is built without crosvm/virtmgr/virtualizationservice"
    ]


def check_attestation_disabled(lines: list[tuple[int, str]]) -> list[str]:
    effective = None
    for _, op, value in _assignments(lines, ATTESTATION_VAR):
        effective = value if op in (":=", "=") or effective is None else effective
    if effective != "true":
        return [
            f"{DEVICE_MK}: {ATTESTATION_VAR} must be 'true' (no RKP HAL on the "
            f"Android 11 vendor); found {effective!r}"
        ]
    return []


def check_terminal_not_standalone(lines: list[tuple[int, str]]) -> list[str]:
    errors = []
    for number, content in lines:
        match = _ASSIGN_RE.match(content)
        if match and match.group(1) == "PRODUCT_PACKAGES":
            if re.search(rf"\b{TERMINAL_APP}\b", match.group(3)):
                errors.append(
                    f"{DEVICE_MK}:{number}: {TERMINAL_APP} in PRODUCT_PACKAGES; it is "
                    "bundled in com.android.virt and apex_available forbids standalone install"
                )
    return errors


def _cmdline_tokens(lines: list[tuple[int, str]]) -> list[str]:
    tokens: list[str] = []
    for _, op, value in _assignments(lines, CMDLINE_VAR):
        if op in (":=", "="):
            tokens = []
        tokens.extend(value.split())
    return tokens


def check_cmdline(lines: list[tuple[int, str]]) -> list[str]:
    tokens = _cmdline_tokens(lines)
    errors = []
    supported = [t for t in tokens if t.startswith(f"{VM_SUPPORTED_KEY}=")]
    if not supported:
        errors.append(f"{BOARD_CONFIG}: {CMDLINE_VAR} is missing {VM_SUPPORTED_KEY}=1")
    elif supported[-1] != f"{VM_SUPPORTED_KEY}=1":
        errors.append(
            f"{BOARD_CONFIG}: {VM_SUPPORTED_KEY} must be 1, effective value is "
            f"{supported[-1].split('=', 1)[1]!r}"
        )
    versions = [t for t in tokens if t.startswith(f"{HYP_VERSION_KEY}=")]
    if not versions or not versions[-1].split("=", 1)[1]:
        errors.append(f"{BOARD_CONFIG}: {CMDLINE_VAR} is missing a non-empty {HYP_VERSION_KEY}=")
    return errors


def check_all(root: pathlib.Path) -> list[str]:
    root = pathlib.Path(root)
    errors: list[str] = []
    device = _read(root, DEVICE_MK, errors)
    board = _read(root, BOARD_CONFIG, errors)
    if device is not None:
        errors += check_inherit(device)
        errors += check_attestation_disabled(device)
        errors += check_terminal_not_standalone(device)
    if board is not None:
        errors += check_cmdline(board)
    return errors


def main(argv: list[str]) -> int:
    root = pathlib.Path(argv[1]) if len(argv) > 1 else pathlib.Path(__file__).resolve().parents[2]
    errors = check_all(root)
    for error in errors:
        print(f"FAIL: {error}", file=sys.stderr)
    if errors:
        return 1
    print("avf contract: OK")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
