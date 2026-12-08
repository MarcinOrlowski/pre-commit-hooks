"""
# require-braces
#
# Checks that each `if`, `else`, `for`, `while` and `do` of QML and JavaScript
# files has braces around its body, also around a single line body. `qmlformat`
# does not add them. For C++, `clang-format` does it (`InsertBraces`).
#
# Without `--fix=yes` it names each statement having no braces and fails.
# With `--fix=yes` it adds the braces in place. A statement it cannot change
# safely stays as it is, with a message: add its braces by hand. Run
# `qmlformat` after it, to put the new braces of a QML file in the QML style.
#
# It reads the code as tokens: names, strings, numbers, comments and signs.
# It does not run the code.
#
# Copyright ©2021-2026 Marcin Orlowski <mail [@] MarcinOrlowski.com>
# https://github.com/MarcinOrlowski/pre-commit-hooks/
#
# Test invocation:
#   pre-commit try-repo . require-braces --verbose --all-files
"""

import argparse
import bisect
import os
import re
import sys
from typing import Dict
from typing import List
from typing import NoReturn
from typing import Optional
from typing import Sequence
from typing import Tuple

NAME = re.compile(r'[A-Za-z_$][\w$]*')
NUMBER = re.compile(r'\d[\w.]*|\.\d\w*')
SIGNS: List[str] = sorted(
    ['>>>=', '...', '===', '!==', '**=', '<<=', '>>=', '>>>', '&&=', '||=', '??=', '=>', '==', '!=', '<=', '>=',
     '&&', '||', '??', '?.', '++', '--', '+=', '-=', '*=', '/=', '%=', '&=', '|=', '^=', '**', '<<', '>>'],
    key = len, reverse = True)
OPENERS: Dict[str, str] = {'(': ')', '[': ']', '{': '}'}
CLOSERS = {')', ']', '}'}
# After these, a "/" starts a regular expression, not a division.
NAMES_BEFORE_REGEX = {'return', 'typeof', 'instanceof', 'in', 'of', 'new', 'delete', 'void', 'throw', 'case', 'do',
                      'else', 'await', 'yield'}
# A line that ends with one of these names goes on in the next line.
NAMES_THAT_GO_ON = {'new', 'typeof', 'in', 'of', 'instanceof', 'delete', 'void', 'await', 'yield'}
# A line that starts with one of these signs goes on from the line before it.
SIGNS_THAT_GO_ON = {'.', '?.', '?', ':', '&&', '||', '??', '+', '-', '*', '/', '%', '**', '==', '===', '!=', '!==',
                    '<', '>', '<=', '>=', '=', ',', '(', '[', '=>', 'in', 'instanceof'}
# A body that starts with one of these is too complex to change: its braces are work for a person.
NAMES_TO_LEAVE = {'do', 'switch', 'try', 'function', 'class', 'else', 'case', 'default'}

# The backtick of a template string, as an escape, to keep this source greppable.
BACKTICK: str = '\x60'


class Token:
    """One piece of the source: a name, sign, string, number or regular expression."""

    def __init__(self, kind: str, text: str, start: int, end: int) -> None:
        self.kind: str = kind
        self.text: str = text
        self.start: int = start
        self.end: int = end


class CannotFix(Exception):
    """The braces of this statement cannot be added safely."""


class Source:
    def __init__(self, text: str) -> None:
        self.text: str = text
        self.newlines: List[int] = [i for i, c in enumerate(text) if c == '\n']
        self.tokens: List[Token] = []
        self.tokenize()
        self.partner: Dict[int, int] = {}
        self.pair_brackets()

    def line_of(self, offset: int) -> int:
        return bisect.bisect_left(self.newlines, offset) + 1

    def indent_of(self, offset: int) -> str:
        start: int = self.text.rfind('\n', 0, offset) + 1
        line: str = self.text[start:offset]
        return line[: len(line) - len(line.lstrip())]

    def error(self, offset: int, message: str) -> NoReturn:
        raise ValueError(f'line {self.line_of(offset)}: {message}')

    def skip_string(self, i: int) -> int:
        quote: str = self.text[i]
        i += 1
        while i < len(self.text):
            c: str = self.text[i]
            if c == '\\':
                i += 2
                continue
            if c == quote:
                return i + 1
            if c == '\n':
                self.error(i, 'a string has no end')
            i += 1
        self.error(i, 'a string has no end')

    def skip_template(self, i: int) -> int:
        i += 1
        while i < len(self.text):
            c: str = self.text[i]
            if c == '\\':
                i += 2
                continue
            if c == BACKTICK:
                return i + 1
            if self.text.startswith('${', i):
                i = self.skip_code_until_brace(i + 2)
                continue
            i += 1
        self.error(i, 'a template string has no end')

    def skip_code_until_brace(self, i: int) -> int:
        depth: int = 0
        while i < len(self.text):
            c: str = self.text[i]
            if c in '\'"':
                i = self.skip_string(i)
            elif c == BACKTICK:
                i = self.skip_template(i)
            elif c == '{':
                depth += 1
                i += 1
            elif c == '}':
                if depth == 0:
                    return i + 1
                depth -= 1
                i += 1
            else:
                i += 1
        self.error(i, 'a template string has no end')

    def skip_regex(self, i: int) -> int:
        i += 1
        in_class: bool = False
        while i < len(self.text):
            c: str = self.text[i]
            if c == '\\':
                i += 2
                continue
            if c == '\n':
                self.error(i, 'a regular expression has no end')
            if c == '[':
                in_class = True
            elif c == ']':
                in_class = False
            elif c == '/' and not in_class:
                i += 1
                while i < len(self.text) and (self.text[i].isalnum() or self.text[i] == '_'):
                    i += 1
                return i
            i += 1
        self.error(i, 'a regular expression has no end')

    def regex_can_start(self) -> bool:
        if not self.tokens:
            return True
        last: Token = self.tokens[-1]
        if last.kind == 'name':
            return last.text in NAMES_BEFORE_REGEX
        if last.kind == 'sign':
            return last.text not in (')', ']')
        return False

    def tokenize(self) -> None:
        text: str = self.text
        i: int = 0
        while i < len(text):
            c: str = text[i]
            if c.isspace():
                i += 1
            elif text.startswith('//', i):
                end: int = text.find('\n', i)
                i = len(text) if end < 0 else end
            elif text.startswith('/*', i):
                end: int = text.find('*/', i + 2)
                if end < 0:
                    self.error(i, 'a comment has no end')
                i = end + 2
            elif c in '\'"':
                end: int = self.skip_string(i)
                self.tokens.append(Token('string', text[i:end], i, end))
                i = end
            elif c == BACKTICK:
                end: int = self.skip_template(i)
                self.tokens.append(Token('string', text[i:end], i, end))
                i = end
            elif c == '/' and self.regex_can_start():
                end: int = self.skip_regex(i)
                self.tokens.append(Token('regex', text[i:end], i, end))
                i = end
            else:
                # Python 3.7 is the target, so no walrus operator here.
                name_match = NAME.match(text, i)
                if name_match:
                    self.tokens.append(Token('name', name_match.group(), i, name_match.end()))
                    i = name_match.end()
                    continue
                number_match = NUMBER.match(text, i)
                if number_match:
                    self.tokens.append(Token('number', number_match.group(), i, number_match.end()))
                    i = number_match.end()
                    continue
                sign: str = next((s for s in SIGNS if text.startswith(s, i)), c)
                self.tokens.append(Token('sign', sign, i, i + len(sign)))
                i += len(sign)

    def pair_brackets(self) -> None:
        stack: List[int] = []
        for index, token in enumerate(self.tokens):
            if token.kind != 'sign':
                continue
            if token.text in OPENERS:
                stack.append(index)
            elif token.text in CLOSERS:
                if not stack or OPENERS[self.tokens[stack[-1]].text] != token.text:
                    self.error(token.start, f'"{token.text}" does not close a bracket')
                opener: int = stack.pop()
                self.partner[opener] = index
                self.partner[index] = opener
        if stack:
            self.error(self.tokens[stack[-1]].start, f'"{self.tokens[stack[-1]].text}" is not closed')

    def is_sign(self, index: int, *signs: str) -> bool:
        return 0 <= index < len(self.tokens) and self.tokens[index].kind == 'sign' and self.tokens[index].text in signs

    def is_name(self, index: int, *names: str) -> bool:
        return 0 <= index < len(self.tokens) and self.tokens[index].kind == 'name' and self.tokens[index].text in names

    def same_line(self, first: int, second: int) -> bool:
        return '\n' not in self.text[self.tokens[first].end: self.tokens[second].start]

    def statements_without_braces(self) -> List[Tuple[int, int, int]]:
        """
        Finds the statements having no braces around their body.

        :return: list of (keyword, last token before the body, first token of the body) index tuples.
        """
        found: List[Tuple[int, int, int]] = []
        for index, token in enumerate(self.tokens):
            if token.kind != 'name' or self.is_sign(index - 1, '.', '?.'):
                continue
            if token.text in ('if', 'for', 'while') and self.is_sign(index + 1, '('):
                header_end: int = self.partner[index + 1]
                if token.text == 'while' and self.ends_do_block(index - 1):
                    continue
                found.append((index, header_end, header_end + 1))
            elif token.text == 'else':
                if not self.is_name(index + 1, 'if'):
                    found.append((index, index, index + 1))
            elif token.text == 'do':
                found.append((index, index, index + 1))
        return [entry for entry in found if not self.is_sign(entry[2], '{')]

    def ends_do_block(self, index: int) -> bool:
        return self.is_sign(index, '}') and self.is_name(self.partner[index] - 1, 'do')

    def statement_end(self, index: int) -> int:
        """Returns the index of the last token of the statement that starts at this token."""
        if index >= len(self.tokens):
            raise CannotFix('the body is missing')
        token: Token = self.tokens[index]
        if token.kind == 'sign' and token.text == '{':
            return self.partner[index]
        if token.kind == 'name' and token.text in ('if', 'for', 'while'):
            if not self.is_sign(index + 1, '('):
                raise CannotFix(f'"{token.text}" has no condition')
            end: int = self.statement_end(self.partner[index + 1] + 1)
            if token.text == 'if' and self.is_name(end + 1, 'else'):
                end = self.statement_end(end + 2)
            return end
        if token.kind == 'name' and token.text in NAMES_TO_LEAVE:
            raise CannotFix(f'the body starts with "{token.text}"')
        return self.simple_statement_end(index)

    def simple_statement_end(self, index: int) -> int:
        while True:
            token: Token = self.tokens[index]
            if token.kind == 'sign' and token.text in OPENERS:
                index = self.partner[index]
                token = self.tokens[index]
            elif token.kind == 'sign' and token.text == ';':
                return index
            following: int = index + 1
            if following >= len(self.tokens) or self.is_sign(following, *CLOSERS) or self.is_name(following, 'else'):
                return index
            if not self.same_line(index, following) and not self.goes_on(token, self.tokens[following]):
                return index
            index = following

    @staticmethod
    def goes_on(last: Token, first: Token) -> bool:
        if last.kind == 'sign' and last.text not in (')', ']', '}', '++', '--'):
            return True
        if last.kind == 'name' and last.text in NAMES_THAT_GO_ON:
            return True
        return first.text in SIGNS_THAT_GO_ON and first.kind in ('sign', 'name')

    def brace_edits(self, keyword: int, header_end: int, body: int) -> List[Tuple[int, int, str]]:
        """Returns the edits that put braces around the body: (offset, end, new text), the last edit first."""
        end: int = self.statement_end(body)
        indent: str = self.indent_of(self.tokens[keyword].start)
        edits: List[Tuple[int, int, str]] = []
        last: Token = self.tokens[end]
        if self.is_name(end + 1, 'else'):
            # A comment after the body stays before the brace.
            between: str = self.text[last.end: self.tokens[end + 1].start].rstrip()
            edits.append((last.end, self.tokens[end + 1].start, f'{between}\n{indent}}} '))
        elif end + 1 < len(self.tokens) and self.same_line(end, end + 1):
            edits.append((last.end, last.end, f'\n{indent}}}'))
        else:
            line_end: int = self.text.find('\n', last.end)
            line_end = len(self.text) if line_end < 0 else line_end
            edits.append((line_end, line_end, f'\n{indent}}}'))
        opening: int = self.tokens[header_end].end
        if self.same_line(header_end, body):
            edits.append((opening, self.tokens[body].start, f' {{\n{indent}    '))
        else:
            edits.append((opening, opening, ' {'))
        return edits


def describe(source: Source, keyword: int) -> str:
    token: Token = source.tokens[keyword]
    return f'{source.line_of(token.start)}: "{token.text}" has no braces around its body'


def gen_tmp_filename(filename: str, suffix: str = 'tmp') -> str:
    idx: int = 0
    while True:
        result_name: str = f'{filename}.{suffix}-{idx}'
        try:
            fd: int = os.open(result_name, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except FileExistsError:
            idx += 1
            continue
        os.close(fd)
        return result_name


def save_file(filename: str, text: str) -> None:
    """Writes the file the safe way: a new file first, then a rename over the original."""
    save_filename: str = gen_tmp_filename(filename)
    with open(save_filename, mode = 'w', encoding = 'utf-8') as wfh:
        wfh.write(text)

    bak_filename: str = gen_tmp_filename(filename, 'bak')
    os.rename(filename, bak_filename)
    os.rename(save_filename, filename)
    os.unlink(bak_filename)


def add_braces(text: str, path: str, problems: List[str]) -> str:
    """Returns the text with braces added around every body it can change safely."""
    # The last statement first: an edit changes only the text after its keyword, so the statements
    # before it keep their place. A statement inside another one comes after it, so it gets its
    # braces first.
    limit: int = len(text) + 1
    while True:
        source: Source = Source(text)
        candidates: List[Tuple[int, int, int]] = [entry for entry in source.statements_without_braces()
                                                  if source.tokens[entry[0]].start < limit]
        if not candidates:
            return text
        keyword, header_end, body = candidates[-1]
        limit = source.tokens[keyword].start
        try:
            edits: List[Tuple[int, int, str]] = source.brace_edits(keyword, header_end, body)
        except CannotFix as reason:
            problems.append(f'{path}:{describe(source, keyword)}, '
                            f'and it cannot get them here ({reason}): add them by hand')
            continue
        for start, end, new in edits:
            text = text[:start] + new + text[end:]


def process_file(filename: str, fix: bool) -> bool:
    """
    Checks one file, and corrects it when asked to.

    :return: True when the file has (or had) a statement with no braces.
    """
    with open(filename, mode = 'r', encoding = 'utf-8') as rfh:
        text: str = rfh.read()

    if not fix:
        source: Source = Source(text)
        failed: bool = False
        for keyword, _, _ in source.statements_without_braces():
            print(f'{filename}:{describe(source, keyword)}')
            failed = True
        return failed

    problems: List[str] = []
    fixed: str = add_braces(text, filename, problems)
    for problem in problems:
        print(problem)
    if fixed != text:
        save_file(filename, fixed)
        print(f'Fixed {filename}')
    return bool(problems) or fixed != text


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser: argparse.ArgumentParser = argparse.ArgumentParser()
    parser.add_argument('--fix', action = 'store', dest = 'fix', default = "no",
                        help = 'Adds the missing braces in-place. Supported values: "yes", "no" (default).')
    parser.add_argument('filenames', nargs = '*', help = 'Filenames to check')
    args: argparse.Namespace = parser.parse_args(argv)

    if args.fix not in ["yes", "no"]:
        print(f'Invalid --fix value: {args.fix}')
        return 10
    args.fix: bool = args.fix == "yes"

    return_code: int = 0
    for filename in args.filenames:
        try:
            if process_file(filename, args.fix):
                return_code = 1
        except UnicodeDecodeError:
            print(f'[SKIP] {filename}: not valid UTF-8 text')
            continue
        except ValueError as ex:
            print(f'{filename}: cannot read the code: {ex}')
            return_code = 1
        except OSError as ex:
            print(f'[ERROR] {filename}: {ex}')
            return_code = 1

    return return_code


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
