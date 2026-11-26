#!/usr/bin/env python3
"""A tiny VM emulator used to test jack_compiler.py end to end.

Only the VM commands produced by the compiler are implemented.  OS routines
are simulated in Python (screen drawing is ignored, Keyboard/Stdout are
scriptable) so tests can run the chapter 11 programs without the VM emulator
from the nand2tetris software suite.

Usage:
    python vm_emulator.py <file.vm | directory> [entry_function] [--input TEXT]
"""

from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Iterable


@dataclass
class Function:
    commands: list[str]
    labels: dict[str, int] = field(default_factory=dict)


class VMError(Exception):
    pass


class VM:
    RAM_SIZE = 32768
    STACK_BASE = 256
    HEAP_BASE = 2048

    def __init__(
        self,
        vm_files: Iterable[Path],
        stdin: str = "",
        stdout: object | None = None,
        keys: Iterable[int] = (),
    ) -> None:
        self.functions: dict[str, Function] = {}
        self.statics: dict[int, int] = {}
        for path in vm_files:
            self._load(path)

        self.ram = [0] * self.RAM_SIZE
        self.sp = self.STACK_BASE
        self.lcl = self.sp
        self.arg = self.sp
        self.this = 0
        self.that = 0
        self.heap = self.HEAP_BASE
        self.input_lines = list(stdin.splitlines())
        self.output: list[str] = []
        self._stdout = stdout
        self.keys = list(keys)
        self.return_markers: dict[int, tuple[str, int]] = {}
        self.next_marker = -1
        self.function = ""
        self.ip = 0
        self.steps = 0

    # ------------------------------------------------------------------- load
    def _load(self, path: Path) -> None:
        current = ""
        for raw in path.read_text(encoding="utf-8").splitlines():
            line = raw.split("//", 1)[0].strip()
            if not line:
                continue
            parts = line.split()
            command = parts[0]
            if command == "function":
                current = parts[1]
                self.functions[current] = Function(commands=[])
            elif current == "":
                raise VMError(f"{path}: command outside a function: {line}")
            elif command == "label":
                label = parts[1] if "$" in parts[1] else f"{current}${parts[1]}"
                self.functions[current].labels[label] = len(
                    self.functions[current].commands
                )
            self.functions[current].commands.append(line)

    # ------------------------------------------------------------------ stack
    def _push(self, value: int) -> None:
        self.ram[self.sp] = value
        self.sp += 1

    def _pop(self) -> int:
        self.sp -= 1
        return self.ram[self.sp]

    def _segment(self, segment: str) -> int:
        if segment == "local":
            return self.lcl
        if segment == "argument":
            return self.arg
        if segment == "this":
            return self.this
        if segment == "that":
            return self.that
        raise VMError(f"bad segment: {segment}")

    def _read(self, segment: str, index: int) -> int:
        if segment == "constant":
            return index
        if segment == "temp":
            return self.ram[5 + index]
        if segment == "pointer":
            return self.this if index == 0 else self.that
        if segment == "static":
            return self.statics.get(index, 0)
        return self.ram[self._segment(segment) + index]

    def _write(self, segment: str, index: int, value: int) -> None:
        if segment == "temp":
            self.ram[5 + index] = value
        elif segment == "pointer":
            if index == 0:
                self.this = value
            elif index == 1:
                self.that = value
            else:
                raise VMError("pointer index must be 0 or 1")
        elif segment == "static":
            self.statics[index] = value
        else:
            self.ram[self._segment(segment) + index] = value

    # ------------------------------------------------------------- call/return
    def _call(self, name: str, n_args: int, ret: tuple[str, int]) -> bool:
        """Returns True if the caller should continue at the saved IP."""
        if name not in self.functions:
            result = self._native_call(name, n_args)
            if result is None:
                return True
            self.sp -= n_args
            self._push(result)
            return True

        arg_base = self.sp - n_args
        marker = self.next_marker
        self.next_marker -= 1
        self.return_markers[marker] = (self.function, self.ip)
        for value in (marker, self.lcl, self.arg, self.this, self.that):
            self._push(value)
        self.arg = arg_base
        self.lcl = self.sp
        self.function = name
        self.ip = 0
        return False

    def _return(self) -> bool:
        result = self._pop()
        frame = self.lcl
        marker = self.ram[frame - 5]
        arg_base = self.arg  # the callee's ARG, before restoring the caller's
        self.that = self.ram[frame - 1]
        self.this = self.ram[frame - 2]
        self.arg = self.ram[frame - 3]
        self.lcl = self.ram[frame - 4]
        self.sp = arg_base
        self._push(result)
        caller, ip = self.return_markers.pop(marker)
        self.function = caller
        self.ip = ip
        return marker == -1

    # -------------------------------------------------------------- OS stubs
    def _alloc(self, size: int) -> int:
        base = self.heap
        self.heap += size
        if self.heap >= self.RAM_SIZE:
            raise VMError("out of memory")
        return base

    def _string(self, address: int) -> str:
        length = self.ram[address]
        return "".join(chr(self.ram[address + 1 + i]) for i in range(length))

    def _print(self, text: str) -> None:
        self.output.append(text)
        if self._stdout is not None:
            self._stdout.write(text)

    def _next_input(self) -> str:
        return self.input_lines.pop(0) if self.input_lines else ""

    def _native_call(self, name: str, n_args: int) -> int | None:
        args = [self.ram[self.sp - n_args + i] for i in range(n_args)]
        if name == "Memory.alloc" or name == "Array.new":
            return self._alloc(args[0])
        if name == "Memory.deAlloc":
            return 0
        if name == "Memory.peek":
            return self.ram[args[0]]
        if name == "Memory.poke":
            self.ram[args[0]] = args[1]
            return 0
        if name == "String.new":
            address = self._alloc(args[0] + 2)
            self.ram[address] = 0
            return address
        if name == "String.appendChar":
            address = args[0]
            index = self.ram[address]
            self.ram[address + 1 + index] = args[1]
            self.ram[address] = index + 1
            return address
        if name == "String.length":
            return self.ram[args[0]]
        if name == "String.charAt":
            return self.ram[args[0] + 1 + args[1]]
        if name == "String.setCharAt":
            self.ram[args[0] + 1 + args[1]] = args[2]
            return args[0]
        if name == "String.eraseLastChar":
            self.ram[args[0]] -= 1
            return args[0]
        if name == "String.intValue":
            return int(self._string(args[0]) or "0")
        if name == "Math.multiply":
            return args[0] * args[1]
        if name == "Math.divide":
            return int(args[0] / args[1]) if args[1] else 0
        if name == "Math.mod":
            return args[0] % args[1] if args[1] else 0
        if name in ("Math.abs", "Math.sqrt"):
            value = abs(args[0])
            return int(value**0.5) if name == "Math.sqrt" else value
        if name == "Math.pow10":
            return 10 ** args[0]
        if name == "Output.printString":
            self._print(self._string(args[0]))
            return 0
        if name == "Output.printInt":
            self._print(str(args[0]))
            return 0
        if name == "Output.printChar":
            self._print(chr(args[0]))
            return 0
        if name == "Output.println":
            self._print("\n")
            return 0
        if name in (
            "Output.clearScreen", "Output.moveCursor", "Output.setCursor",
            "Screen.clearScreen", "Screen.setColor", "Screen.drawPixel",
            "Screen.drawLine", "Screen.drawRectangle", "Screen.drawCircle",
            "Sys.wait", "Sys.halt",
        ):
            return 0
        if name in ("Output.getCursorX", "Output.getCursorY"):
            return 0
        if name == "Keyboard.readInt":
            self._print(self._string(args[0]))
            try:
                return int(self._next_input(), 10)
            except ValueError:
                return 0
        if name == "Keyboard.readChar":
            if not self.input_lines:
                return 0
            return ord(self._next_input()[:1] or "\0")
        if name == "Keyboard.readLine":
            text = self._next_input()
            address = self._alloc(len(text) + 1)
            self.ram[address] = len(text)
            for i, char in enumerate(text):
                self.ram[address + 1 + i] = ord(char)
            return address
        if name == "Keyboard.keyPressed":
            return self.keys.pop(0) if self.keys else 0
        if name == "Sys.error":
            return 0
        raise VMError(f"unsupported OS call: {name}")

    def _label(self, name: str) -> int:
        labels = self.functions[self.function].labels
        if name in labels:
            return labels[name]
        qualified = f"{self.function}${name}"
        if qualified in labels:
            return labels[qualified]
        for func in self.functions.values():
            if name in func.labels:
                return func.labels[name]
        raise VMError(f"unknown label: {name}")

    # ------------------------------------------------------------------- run
    def run(self, entry: str = "Main.main", args: Iterable[int] = (), max_steps: int = 500000) -> str:
        args = list(args)
        for value in args:
            self._push(value)
        self._call(entry, len(args), (-1, 0))

        while self.steps < max_steps:
            self.steps += 1
            func = self.functions.get(self.function)
            if func is None or self.ip >= len(func.commands):
                if self.function == "":
                    break
                raise VMError(f"function {self.function} ended without return")
            line = func.commands[self.ip]
            self.ip += 1
            parts = line.split()
            op = parts[0]

            if op == "function":
                for _ in range(int(parts[2])):
                    self._push(0)
                self.lcl = self.sp - int(parts[2])
            elif op == "push":
                self._push(self._read(parts[1], int(parts[2])))
            elif op == "pop":
                self._write(parts[1], int(parts[2]), self._pop())
            elif op in ("add", "sub", "and", "or"):
                y = self._pop()
                x = self._pop()
                self._push(
                    {"add": x + y, "sub": x - y, "and": x & y, "or": x | y}[op]
                )
            elif op in ("neg", "not"):
                self._push(-self._pop() if op == "neg" else ~self._pop())
            elif op in ("eq", "gt", "lt"):
                y = self._pop()
                x = self._pop()
                self._push(-1 if {"eq": x == y, "gt": x > y, "lt": x < y}[op] else 0)
            elif op == "goto":
                self.ip = self._label(parts[1])
            elif op == "if-goto":
                if self._pop() != 0:
                    self.ip = self._label(parts[1])
            elif op == "label":
                pass
            elif op == "call":
                if not self._call(parts[1], int(parts[2]), (self.function, self.ip)):
                    continue
            elif op == "return":
                if self._return():
                    break
            else:
                raise VMError(f"unknown VM command: {line}")
        else:
            raise VMError(f"execution exceeded {max_steps} steps")
        return "".join(self.output)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run compiled Jack/VM programs")
    parser.add_argument("path", type=Path, help="a .vm file or a directory")
    parser.add_argument("entry", nargs="?", default="Main.main")
    parser.add_argument("--input", default="", help="stdin, lines separated by \\n")
    parser.add_argument("--keys", default="", help="comma separated Keyboard.keyPressed codes")
    args = parser.parse_args(argv)

    files = [args.path] if args.path.is_file() else sorted(args.path.glob("*.vm"))
    keys = [int(value) for value in args.keys.split(",") if value.strip()]
    vm = VM(files, stdin=args.input.replace("\\n", "\n"), stdout=sys.stdout, keys=keys)
    try:
        vm.run(args.entry)
    except VMError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
