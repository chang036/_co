#!/usr/bin/env python3
"""nand2tetris Jack compiler (projects 10, 11 and 12).

Compiles .jack files into .vm files.  The tokenizer and the XML compilation
engine also produce the output required by project 10 (and project 9 for the
token list), which is handy for checking the front end against the reference
files.

Usage:
    python jack_compiler.py <file.jack | directory> [-o OUTPUT]
                            [--vm | --xml | --tokens]

Default mode is --vm.  For a directory input, every .jack file is compiled
and the .vm/.xml files are written next to the source (or into OUTPUT when
-o is given).
"""

from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass
from pathlib import Path
from xml.sax.saxutils import escape

KEYWORDS = {
    "class", "constructor", "function", "method", "field", "static",
    "var", "int", "char", "boolean", "void", "true", "false", "null",
    "this", "let", "do", "if", "else", "while", "return",
}
SYMBOLS = set("{}()[].,;+-*/&|<>=~")
OPS = {"+", "-", "*", "/", "&", "|", "<", ">", "="}
UNARY_OPS = {"-", "~"}
KEYWORD_CONSTANTS = {"true", "false", "null", "this"}
VARIABLE_KINDS = {"static", "field", "var", "argument"}
CLASS_VAR_KINDS = {"static", "field"}
SUBROUTINE_KINDS = {"constructor", "function", "method"}
PRIMITIVE_TYPES = {"int", "char", "boolean", "void"}


class CompileError(Exception):
    """Raised when the source does not follow the Jack grammar."""


@dataclass(frozen=True)
class Token:
    kind: str
    value: str
    line: int


class JackTokenizer:
    """Removes comments and splits a Jack source file into tokens."""

    def __init__(self, source: str) -> None:
        self.tokens = self._tokenize(source)
        self.index = 0

    def _tokenize(self, source: str) -> list[Token]:
        result: list[Token] = []
        i = 0
        line = 1
        n = len(source)

        while i < n:
            ch = source[i]
            if ch == "\n":
                line += 1
                i += 1
            elif ch.isspace():
                i += 1
            elif ch == "/" and i + 1 < n and source[i + 1] == "/":
                while i < n and source[i] != "\n":
                    i += 1
            elif ch == "/" and i + 1 < n and source[i + 1] == "*":
                i += 2
                while i + 1 < n and not (source[i] == "*" and source[i + 1] == "/"):
                    if source[i] == "\n":
                        line += 1
                    i += 1
                if i + 1 >= n:
                    raise CompileError(f"line {line}: unterminated block comment")
                i += 2
            elif ch == '"':
                start_line = line
                i += 1
                text: list[str] = []
                while i < n and source[i] != '"':
                    if source[i] == "\n":
                        raise CompileError(
                            f"line {start_line}: unterminated string constant"
                        )
                    text.append(source[i])
                    i += 1
                if i >= n:
                    raise CompileError(
                        f"line {start_line}: unterminated string constant"
                    )
                i += 1  # closing quote
                result.append(Token("stringConstant", "".join(text), start_line))
            elif ch.isalpha() or ch == "_":
                start = i
                while i < n and (source[i].isalnum() or source[i] == "_"):
                    i += 1
                word = source[start:i]
                kind = "keyword" if word in KEYWORDS else "identifier"
                result.append(Token(kind, word, line))
            elif ch.isdigit():
                start = i
                while i < n and source[i].isdigit():
                    i += 1
                value = source[start:i]
                number = int(value)
                if number > 32767:
                    raise CompileError(
                        f"line {line}: integer constant out of range: {value}"
                    )
                result.append(Token("integerConstant", value, line))
            elif ch in SYMBOLS:
                result.append(Token("symbol", ch, line))
                i += 1
            else:
                raise CompileError(f"line {line}: unexpected character {ch!r}")
        return result

    # --------------------------------------------------------- token stream
    def has_more_tokens(self) -> bool:
        return self.index < len(self.tokens)

    def peek(self, offset: int = 0) -> Token | None:
        pos = self.index + offset
        return self.tokens[pos] if pos < len(self.tokens) else None

    def advance(self) -> Token:
        token = self.peek()
        if token is None:
            raise CompileError("unexpected end of file")
        self.index += 1
        return token

    def expect(self, value: str, kind: str | None = None) -> Token:
        token = self.peek()
        if token is None or token.value != value or (
            kind is not None and token.kind != kind
        ):
            found = "end of file" if token is None else repr(token.value)
            raise CompileError(
                f"line {token.line if token else '?'}: expected {value!r}, found {found}"
            )
        return self.advance()

    def expect_kind(self, kind: str) -> Token:
        token = self.peek()
        if token is None or token.kind != kind:
            found = "end of file" if token is None else repr(token.value)
            raise CompileError(
                f"line {token.line if token else '?'}: expected {kind}, found {found}"
            )
        return self.advance()


def token_xml(tokens: list[Token]) -> str:
    """Project 9 style <tokens> output."""
    lines = ["<tokens>"]
    for token in tokens:
        lines.append(f"<{token.kind}> {escape(token.value)} </{token.kind}>")
    lines.append("</tokens>")
    return "\n".join(lines) + "\n"


class XMLCompilationEngine:
    """Project 10 parser: emits the reference XML parse tree."""

    def __init__(self, tokenizer: JackTokenizer) -> None:
        self.t = tokenizer
        self.lines: list[str] = []
        self.indent = 0

    def _write(self, text: str) -> None:
        self.lines.append("  " * self.indent + text)

    def _open(self, tag: str) -> None:
        self._write(f"<{tag}>")
        self.indent += 1

    def _close(self, tag: str) -> None:
        self.indent -= 1
        self._write(f"</{tag}>")

    def _write_token(self) -> None:
        token = self.t.advance()
        value = escape(token.value, {'"': "&quot;"})
        self._write(f"<{token.kind}> {value} </{token.kind}>")

    def _take(self, value: str) -> None:
        token = self.t.peek()
        if token is None or token.value != value:
            found = "end of file" if token is None else repr(token.value)
            raise CompileError(
                f"line {token.line if token else '?'}: expected {value!r}, found {found}"
            )
        self._write_token()

    def compile(self) -> str:
        self._open("class")
        self._take("class")
        self._write_token()  # class name
        self._take("{")
        while self.t.peek() is not None and self.t.peek().value in CLASS_VAR_KINDS:
            self.compile_class_var_dec()
        while self.t.peek() is not None and self.t.peek().value in SUBROUTINE_KINDS:
            self.compile_subroutine()
        self._take("}")
        self._close("class")
        return "\n".join(self.lines) + "\n"

    def compile_class_var_dec(self) -> None:
        self._open("classVarDec")
        self._write_token()  # static | field
        self._write_token()  # type
        self._write_token()  # varName
        while self.t.peek().value == ",":
            self._write_token()
            self._write_token()
        self._take(";")
        self._close("classVarDec")

    def compile_subroutine(self) -> None:
        self._open("subroutineDec")
        self._write_token()  # constructor | function | method
        self._write_token()  # void | type
        self._write_token()  # subroutineName
        self._take("(")
        self.compile_parameter_list()
        self._take(")")
        self.compile_subroutine_body()
        self._close("subroutineDec")

    def compile_parameter_list(self) -> None:
        self._open("parameterList")
        if self.t.peek().value != ")":
            self._write_token()  # type
            self._write_token()  # varName
            while self.t.peek().value == ",":
                self._write_token()
                self._write_token()
                self._write_token()
        self._close("parameterList")

    def compile_subroutine_body(self) -> None:
        self._open("subroutineBody")
        self._take("{")
        while self.t.peek().value == "var":
            self.compile_var_dec()
        self.compile_statements()
        self._take("}")
        self._close("subroutineBody")

    def compile_var_dec(self) -> None:
        self._open("varDec")
        self._take("var")
        self._write_token()  # type
        self._write_token()  # varName
        while self.t.peek().value == ",":
            self._write_token()
            self._write_token()
        self._take(";")
        self._close("varDec")

    def compile_statements(self) -> None:
        statements = {"let", "if", "while", "do", "return"}
        self._open("statements")
        while self.t.peek() is not None and self.t.peek().value in statements:
            keyword = self.t.peek().value
            if keyword == "let":
                self.compile_let()
            elif keyword == "if":
                self.compile_if()
            elif keyword == "while":
                self.compile_while()
            elif keyword == "do":
                self.compile_do()
            else:
                self.compile_return()
        self._close("statements")

    def compile_let(self) -> None:
        self._open("letStatement")
        self._take("let")
        self._write_token()  # varName
        if self.t.peek().value == "[":
            self._write_token()
            self.compile_expression()
            self._take("]")
        self._take("=")
        self.compile_expression()
        self._take(";")
        self._close("letStatement")

    def compile_if(self) -> None:
        self._open("ifStatement")
        self._take("if")
        self._take("(")
        self.compile_expression()
        self._take(")")
        self._take("{")
        self.compile_statements()
        self._take("}")
        if self.t.peek().value == "else":
            self._take("else")
            self._take("{")
            self.compile_statements()
            self._take("}")
        self._close("ifStatement")

    def compile_while(self) -> None:
        self._open("whileStatement")
        self._take("while")
        self._take("(")
        self.compile_expression()
        self._take(")")
        self._take("{")
        self.compile_statements()
        self._take("}")
        self._close("whileStatement")

    def compile_do(self) -> None:
        self._open("doStatement")
        self._take("do")
        self.compile_subroutine_call()
        self._take(";")
        self._close("doStatement")

    def compile_return(self) -> None:
        self._open("returnStatement")
        self._take("return")
        if self.t.peek().value != ";":
            self.compile_expression()
        self._take(";")
        self._close("returnStatement")

    def compile_expression(self) -> None:
        self._open("expression")
        self.compile_term()
        while self.t.peek().value in OPS:
            self._write_token()
            self.compile_term()
        self._close("expression")

    def compile_term(self) -> None:
        self._open("term")
        token = self.t.peek()
        assert token is not None
        if token.value == "(":
            self._write_token()
            self.compile_expression()
            self._take(")")
        elif token.value in UNARY_OPS:
            self._write_token()
            self.compile_term()
        else:
            self._write_token()
            if token.kind == "identifier" and self.t.peek().value == "[":
                self._write_token()
                self.compile_expression()
                self._take("]")
            elif token.kind == "identifier" and self.t.peek().value in (".", "("):
                self.compile_subroutine_call_tail()
        self._close("term")

    def compile_subroutine_call(self) -> None:
        self._write_token()  # subroutineName | className | varName
        self.compile_subroutine_call_tail()

    def compile_subroutine_call_tail(self) -> None:
        if self.t.peek().value == ".":
            self._write_token()
            self._write_token()  # subroutineName
        self._take("(")
        self.compile_expression_list()
        self._take(")")

    def compile_expression_list(self) -> None:
        self._open("expressionList")
        if self.t.peek().value != ")":
            self.compile_expression()
            while self.t.peek().value == ",":
                self._write_token()
                self.compile_expression()
        self._close("expressionList")


class SymbolTable:
    """Two-level scope: class (static/field) and subroutine (local/argument)."""

    def __init__(self) -> None:
        self.class_scope: dict[str, tuple[str, str, int]] = {}
        self.subroutine_scope: dict[str, tuple[str, str, int]] = {}
        self.counts = {"static": 0, "field": 0, "local": 0, "argument": 0}

    def reset(self) -> None:
        self.subroutine_scope = {}
        self.counts["local"] = 0
        self.counts["argument"] = 0

    def define(self, name: str, type_: str, kind: str) -> None:
        if kind not in self.counts:
            raise CompileError(f"unknown symbol kind: {kind}")
        table = self.subroutine_scope if kind in {"local", "argument"} else self.class_scope
        index = self.counts[kind]
        self.counts[kind] += 1
        table[name] = (type_, kind, index)

    def lookup(self, name: str) -> tuple[str, str, int] | None:
        return self.subroutine_scope.get(name) or self.class_scope.get(name)

    def kind_of(self, name: str) -> str | None:
        entry = self.lookup(name)
        return entry[1] if entry else None

    def type_of(self, name: str) -> str:
        entry = self.lookup(name)
        if entry is None:
            raise CompileError(f"undeclared identifier: {name}")
        return entry[0]

    def index_of(self, name: str) -> int:
        entry = self.lookup(name)
        if entry is None:
            raise CompileError(f"undeclared identifier: {name}")
        return entry[2]

    def var_count(self, kind: str) -> int:
        return self.counts[kind]


SEGMENTS = {"static": "static", "field": "this", "local": "local", "argument": "argument"}
ARITHMETIC = {
    "+": "add", "-": "sub", "&": "and", "|": "or",
    "<": "lt", ">": "gt", "=": "eq", "~": "not",
}


class VMWriter:
    """Emits VM commands, one per line."""

    def __init__(self) -> None:
        self.lines: list[str] = []

    def emit(self, *lines: str) -> None:
        self.lines.extend(lines)

    def write_push(self, segment: str, index: int | str) -> None:
        self.emit(f"push {segment} {index}")

    def write_pop(self, segment: str, index: int | str) -> None:
        self.emit(f"pop {segment} {index}")

    def write_arithmetic(self, command: str) -> None:
        self.emit(command)

    def write_label(self, label: str) -> None:
        self.emit(f"label {label}")

    def write_goto(self, label: str) -> None:
        self.emit(f"goto {label}")

    def write_if(self, label: str) -> None:
        self.emit(f"if-goto {label}")

    def write_call(self, name: str, n_args: int) -> None:
        self.emit(f"call {name} {n_args}")

    def write_function(self, name: str, n_locals: int) -> None:
        self.emit(f"function {name} {n_locals}")

    def write_return(self) -> None:
        self.emit("return")

    def source(self) -> str:
        return "\n".join(self.lines) + "\n"


class CompilationEngine:
    """Project 11 compiler: Jack AST -> VM commands."""

    def __init__(self, tokenizer: JackTokenizer) -> None:
        self.t = tokenizer
        self.symbols = SymbolTable()
        self.writer = VMWriter()
        self.class_name = ""
        self.current_function = ""
        self.label_counter = 0

    def compile(self) -> str:
        self.t.expect("class")
        self.class_name = self.t.expect_kind("identifier").value
        self.t.expect("{")
        while self.t.peek() is not None and self.t.peek().value in CLASS_VAR_KINDS:
            self.compile_class_var_dec()
        while self.t.peek() is not None and self.t.peek().value in SUBROUTINE_KINDS:
            self.compile_subroutine()
        self.t.expect("}")
        if self.t.has_more_tokens():
            token = self.t.peek()
            raise CompileError(f"line {token.line}: unexpected token {token.value!r}")
        return self.writer.source()

    # ------------------------------------------------------------ declarations
    def compile_class_var_dec(self) -> None:
        kind = self.t.advance().value  # static | field
        type_ = self.compile_type()
        self.symbols.define(self.t.expect_kind("identifier").value, type_, kind)
        while self.t.peek().value == ",":
            self.t.advance()
            self.symbols.define(self.t.expect_kind("identifier").value, type_, kind)
        self.t.expect(";")

    def compile_type(self) -> str:
        token = self.t.peek()
        if token is None or token.kind not in {"keyword", "identifier"}:
            raise CompileError("expected a type")
        if token.value not in PRIMITIVE_TYPES and token.kind != "identifier":
            raise CompileError(f"line {token.line}: invalid type {token.value!r}")
        return self.t.advance().value

    def compile_subroutine(self) -> None:
        kind = self.t.advance().value  # constructor | function | method
        self.compile_type()  # return type (ignored by the VM backend)
        name = self.t.expect_kind("identifier").value
        self.current_function = f"{self.class_name}.{name}"
        self.symbols.reset()
        self.t.expect("(")
        self.compile_parameter_list()
        self.t.expect(")")
        self.compile_subroutine_body(kind)

    def compile_parameter_list(self) -> None:
        if self.t.peek().value == ")":
            return
        type_ = self.compile_type()
        self.symbols.define(self.t.expect_kind("identifier").value, type_, "argument")
        while self.t.peek().value == ",":
            self.t.advance()
            type_ = self.compile_type()
            self.symbols.define(self.t.expect_kind("identifier").value, type_, "argument")

    def compile_subroutine_body(self, kind: str) -> None:
        self.t.expect("{")
        while self.t.peek().value == "var":
            self.compile_var_dec()

        self.writer.write_function(self.current_function, self.symbols.var_count("local"))
        if kind == "method":
            self.writer.write_push("argument", 0)
            self.writer.write_pop("pointer", 0)
        elif kind == "constructor":
            self.writer.write_push("constant", self.symbols.var_count("field"))
            self.writer.write_call("Memory.alloc", 1)
            self.writer.write_pop("pointer", 0)

        self.compile_statements()
        self.t.expect("}")

    def compile_var_dec(self) -> None:
        self.t.expect("var")
        type_ = self.compile_type()
        self.symbols.define(self.t.expect_kind("identifier").value, type_, "local")
        while self.t.peek().value == ",":
            self.t.advance()
            self.symbols.define(self.t.expect_kind("identifier").value, type_, "local")
        self.t.expect(";")

    # -------------------------------------------------------------- statements
    def compile_statements(self) -> None:
        statements = {"let", "if", "while", "do", "return"}
        while self.t.peek() is not None and self.t.peek().value in statements:
            keyword = self.t.peek().value
            if keyword == "let":
                self.compile_let()
            elif keyword == "if":
                self.compile_if()
            elif keyword == "while":
                self.compile_while()
            elif keyword == "do":
                self.compile_do()
            else:
                self.compile_return()

    def compile_let(self) -> None:
        self.t.expect("let")
        name = self.t.expect_kind("identifier").value
        segment, index = self.variable(name)

        if self.t.peek().value == "[":
            self.t.advance()
            self.compile_expression()  # index expression
            self.t.expect("]")
            self.writer.write_push(segment, index)  # base address
            self.writer.write_arithmetic("add")
            self.writer.write_pop("pointer", 1)  # THAT = target address
            self.writer.write_push("pointer", 1)  # keep it across the RHS
            self.t.expect("=")
            self.compile_expression()  # may overwrite THAT with another array access
            self.writer.write_pop("temp", 0)
            self.writer.write_pop("pointer", 1)  # restore target address
            self.writer.write_push("temp", 0)
            self.writer.write_pop("that", 0)
        else:
            self.t.expect("=")
            self.compile_expression()
            self.writer.write_pop(segment, index)
        self.t.expect(";")

    def compile_if(self) -> None:
        self.t.expect("if")
        self.t.expect("(")
        self.compile_expression()
        self.t.expect(")")
        self.t.expect("{")
        else_label = self.new_label("IF_ELSE")
        end_label = self.new_label("IF_END")
        self.writer.write_arithmetic("not")  # VM if-goto jumps when true
        self.writer.write_if(else_label)
        self.compile_statements()
        self.t.expect("}")
        if self.t.peek().value == "else":
            self.writer.write_goto(end_label)
            self.writer.write_label(else_label)
            self.t.advance()
            self.t.expect("{")
            self.compile_statements()
            self.t.expect("}")
            self.writer.write_label(end_label)
        else:
            self.writer.write_label(else_label)

    def compile_while(self) -> None:
        self.t.expect("while")
        loop_label = self.new_label("WHILE")
        end_label = self.new_label("WHILE_END")
        self.writer.write_label(loop_label)
        self.t.expect("(")
        self.compile_expression()
        self.t.expect(")")
        self.writer.write_arithmetic("not")
        self.writer.write_if(end_label)
        self.t.expect("{")
        self.compile_statements()
        self.t.expect("}")
        self.writer.write_goto(loop_label)
        self.writer.write_label(end_label)

    def compile_do(self) -> None:
        self.t.expect("do")
        self.compile_subroutine_call()
        self.writer.write_pop("temp", 0)
        self.t.expect(";")

    def compile_return(self) -> None:
        self.t.expect("return")
        if self.t.peek().value == ";":
            self.writer.write_push("constant", 0)
        else:
            self.compile_expression()
        self.writer.write_return()
        self.t.expect(";")

    # ------------------------------------------------------------ expressions
    def compile_expression(self) -> None:
        self.compile_term()
        while self.t.peek().value in OPS:
            op = self.t.advance().value
            self.compile_term()
            if op == "*":
                self.writer.write_call("Math.multiply", 2)
            elif op == "/":
                self.writer.write_call("Math.divide", 2)
            else:
                self.writer.write_arithmetic(ARITHMETIC[op])

    def compile_term(self) -> None:
        token = self.t.peek()
        if token is None:
            raise CompileError("unexpected end of file in expression")

        if token.kind == "integerConstant":
            self.writer.write_push("constant", int(self.t.advance().value))
        elif token.kind == "stringConstant":
            text = self.t.advance().value
            self.writer.write_push("constant", len(text))
            self.writer.write_call("String.new", 1)
            for char in text:
                self.writer.write_push("constant", ord(char))
                self.writer.write_call("String.appendChar", 2)
        elif token.value in KEYWORD_CONSTANTS:
            keyword = self.t.advance().value
            if keyword == "true":
                self.writer.write_push("constant", 1)
                self.writer.write_arithmetic("neg")  # true == -1
            elif keyword == "this":
                self.writer.write_push("pointer", 0)
            else:  # false, null
                self.writer.write_push("constant", 0)
        elif token.value == "(":
            self.t.advance()
            self.compile_expression()
            self.t.expect(")")
        elif token.value in UNARY_OPS:
            op = self.t.advance().value
            self.compile_term()
            self.writer.write_arithmetic("neg" if op == "-" else "not")
        elif token.kind == "identifier":
            following = self.t.peek(1)
            if following is not None and following.value == "[":
                name = self.t.advance().value
                self.t.advance()  # '['
                self.compile_expression()
                self.t.expect("]")
                segment, index = self.variable(name)
                self.writer.write_push(segment, index)
                self.writer.write_arithmetic("add")
                self.writer.write_pop("pointer", 1)
                self.writer.write_push("that", 0)
            elif following is not None and following.value in (".", "("):
                self.compile_subroutine_call()
            else:
                segment, index = self.variable(self.t.advance().value)
                self.writer.write_push(segment, index)
        else:
            raise CompileError(f"line {token.line}: invalid term {token.value!r}")

    def compile_subroutine_call(self) -> None:
        first = self.t.expect_kind("identifier").value
        n_args = 0
        if self.t.peek().value == ".":
            self.t.advance()
            second = self.t.expect_kind("identifier").value
            kind = self.symbols.kind_of(first)
            if kind is None:
                call_name = f"{first}.{second}"
            else:
                call_name = f"{self.symbols.type_of(first)}.{second}"
                segment = SEGMENTS[kind]
                self.writer.write_push(segment, self.symbols.index_of(first))
                n_args = 1
        else:
            call_name = f"{self.class_name}.{first}"
        self.t.expect("(")
        n_args += self.compile_expression_list()
        self.t.expect(")")
        self.writer.write_call(call_name, n_args)

    def compile_expression_list(self) -> int:
        if self.t.peek().value == ")":
            return 0
        count = 1
        self.compile_expression()
        while self.t.peek().value == ",":
            self.t.advance()
            self.compile_expression()
            count += 1
        return count

    # ----------------------------------------------------------------- helpers
    def variable(self, name: str) -> tuple[str, int]:
        kind = self.symbols.kind_of(name)
        if kind is None:
            raise CompileError(f"undeclared identifier in {self.current_function}: {name}")
        return SEGMENTS[kind], self.symbols.index_of(name)

    def new_label(self, tag: str) -> str:
        self.label_counter += 1
        return f"{self.current_function}${tag}.{self.label_counter}"


def compile_source(source: str, mode: str = "vm") -> str:
    tokenizer = JackTokenizer(source)
    if mode == "tokens":
        return token_xml(tokenizer.tokens)
    if mode == "xml":
        return XMLCompilationEngine(tokenizer).compile()
    if mode == "vm":
        return CompilationEngine(tokenizer).compile()
    raise ValueError(f"unknown output mode: {mode}")


def compile_path(path: Path, mode: str, output: Path | None) -> list[Path]:
    """Compile a .jack file or a directory of .jack files."""
    suffix = {"vm": ".vm", "xml": ".xml", "tokens": ".xml"}[mode]
    files = [path] if path.is_file() else sorted(path.glob("*.jack"))
    if not files:
        raise CompileError(f"no .jack files found in {path}")

    written: list[Path] = []
    for source_file in files:
        if source_file.suffix != ".jack":
            raise CompileError(f"not a .jack file: {source_file}")
        if output is None:
            target = source_file.with_suffix(suffix)
        elif output.is_dir() or len(files) > 1:
            output.mkdir(parents=True, exist_ok=True)
            target = output / (source_file.stem + suffix)
        else:
            target = output

        try:
            result = compile_source(source_file.read_text(encoding="utf-8"), mode)
        except CompileError as exc:
            raise CompileError(f"{source_file}: {exc}") from exc
        with target.open("w", encoding="utf-8", newline="\n") as stream:
            stream.write(result)
        written.append(target)
    return written


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Compile Jack source to VM code")
    parser.add_argument("path", type=Path, help="a .jack file or a directory")
    parser.add_argument("-o", "--output", type=Path, help="output file or directory")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--vm", action="store_true", help="emit .vm (default)")
    group.add_argument("--xml", action="store_true", help="emit parse tree XML")
    group.add_argument("--tokens", action="store_true", help="emit token XML")
    args = parser.parse_args(argv)

    mode = "xml" if args.xml else "tokens" if args.tokens else "vm"
    try:
        written = compile_path(args.path, mode, args.output)
    except (CompileError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    for target in written:
        print(target)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
