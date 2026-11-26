#!/usr/bin/env python3
"""Tests for jack_compiler.py.

Run with:  python -m unittest discover -s tests -v

Project 10 reference XML checks the front end; chapter 11 programs are
compiled and executed with a small VM emulator to check code generation.
"""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))

from jack_compiler import CompileError, compile_source  # noqa: E402
from vm_emulator import VM, VMError  # noqa: E402

ROOT = HERE.parents[1]
PROJECT10 = ROOT / "10"
PROJECT11 = ROOT / "11"
PROJECT12 = ROOT / "12"


class CompilerTests(unittest.TestCase):
    # --------------------------------------------------------------- helpers
    def compile_project(self, name: str, root: Path = PROJECT11) -> list[Path]:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        output = Path(temp.name)
        sources = sorted((root / name).glob("*.jack"))
        self.assertTrue(sources, f"no .jack files in {root / name}")
        for source in sources:
            vm = compile_source(source.read_text(encoding="utf-8"), "vm")
            (output / (source.stem + ".vm")).write_text(vm, encoding="utf-8", newline="\n")
        return sorted(output.glob("*.vm"))

    def emulator(self, files: list[Path], **kwargs: object) -> VM:
        return VM(files, **kwargs)

    # ----------------------------------------------------------- project 10
    def test_tokenizer_and_parse_tree_match_project10(self) -> None:
        for project in ("ArrayTest", "ExpressionLessSquare", "Square"):
            for source in sorted((PROJECT10 / project).glob("*.jack")):
                jack = source.read_text(encoding="utf-8")
                for mode, suffix in (("tokens", "T.xml"), ("xml", ".xml")):
                    expected = (source.with_name(source.stem + suffix)).read_text(
                        encoding="utf-8"
                    )
                    with self.subTest(file=source.name, mode=mode):
                        self.assertEqual(compile_source(jack, mode), expected)

    def test_invalid_source_reports_error(self) -> None:
        with self.assertRaises(CompileError):
            compile_source("class Broken { function void f() { let x = ; } }", "vm")

    # ----------------------------------------------------------- project 11
    def test_all_project11_sources_compile(self) -> None:
        for project in ("Average", "ComplexArrays", "ConvertToBin", "Pong", "Seven", "Square"):
            with self.subTest(project=project):
                files = self.compile_project(project)
                self.assertEqual(
                    len(files), len(list((PROJECT11 / project).glob("*.jack")))
                )
                for file in files:
                    text = file.read_text(encoding="utf-8")
                    self.assertTrue(text.startswith("function "))
                    self.assertIn("\nreturn\n", text)
                    # Loading the file also validates labels and commands.
                    self.emulator(files)

    def test_project12_os_sources_compile(self) -> None:
        for source in sorted(PROJECT12.glob("*.jack")):
            with self.subTest(file=source.name):
                vm = compile_source(source.read_text(encoding="utf-8"), "vm")
                self.assertIn("function ", vm)

    def test_seven(self) -> None:
        vm = self.emulator(self.compile_project("Seven"))
        self.assertEqual(vm.run(), "7")

    def test_average(self) -> None:
        vm = self.emulator(
            self.compile_project("Average"), stdin="3\n10\n20\n30\n"
        )
        self.assertEqual(
            vm.run(),
            "How many numbers? Enter a number: Enter a number: "
            "Enter a number: The average is 20",
        )

    def test_complex_arrays(self) -> None:
        vm = self.emulator(self.compile_project("ComplexArrays"))
        output = vm.run()
        self.assertEqual(
            output.splitlines(),
            [
                "Test 1: expected result: 5; actual result: 5",
                "Test 2: expected result: 40; actual result: 40",
                "Test 3: expected result: 0; actual result: 0",
                "Test 4: expected result: 77; actual result: 77",
                "Test 5: expected result: 110; actual result: 110",
            ],
        )

    def test_convert_to_bin(self) -> None:
        vm = self.emulator(self.compile_project("ConvertToBin"))
        value = 0b1011001110001101
        vm.ram[8000] = value
        vm.run()
        bits = [vm.ram[8000 + i] for i in range(1, 17)]
        # Main.nextMask starts at 1, so RAM[8001] holds the least significant bit.
        expected = [(value >> i) & 1 for i in range(16)]
        self.assertEqual(bits, expected)
        self.assertNotIn(-1, bits)

    def test_square(self) -> None:
        # 81 is the 'q' key: enter the game loop, then quit.
        vm = self.emulator(self.compile_project("Square"), keys=[81])
        vm.run()

    def test_pong(self) -> None:
        # 140 is Pong's quit key; the game prints the final score.
        vm = self.emulator(self.compile_project("Pong"), keys=[140])
        self.assertEqual(vm.run(), "Score: 01Game Over")

    def test_vm_error_is_reported(self) -> None:
        vm = self.emulator(self.compile_project("Seven"))
        with self.assertRaises(VMError):
            vm.run("Main.missing")


if __name__ == "__main__":
    unittest.main()
