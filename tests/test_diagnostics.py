from dataclasses import replace
from typing import NoReturn

import pytest

from bnf_workbench.diagnostics import Diagnostic, DiagnosticCategory, Severity, format_diagnostic
from bnf_workbench.source import SourceSpan, SourceText


def test_formats_syntax_diagnostic_with_source_and_labels() -> None:
    source = SourceText("\n\nint x = ;", "program.c")
    span = SourceSpan(source, source.position_at(10), source.position_at(11))
    diagnostic = Diagnostic(
        "syntax.unexpected_token",
        DiagnosticCategory.SYNTAX,
        "unexpected token",
        span=span,
        expected=("<integer>", "<identifier>", "<integer>", '"("'),
        found=";",
    )

    assert format_diagnostic(diagnostic) == (
        "program.c:3:9: syntax error: unexpected token\n"
        "\n"
        "int x = ;\n"
        "        ^\n"
        'Expected: <integer>, <identifier>, "("\n'
        'Found: ";"'
    )


@pytest.mark.parametrize(
    ("category", "severity", "expected"),
    [
        (DiagnosticCategory.GRAMMAR, Severity.ERROR, "grammar error: problem"),
        (DiagnosticCategory.GRAMMAR, Severity.WARNING, "grammar warning: problem"),
        (DiagnosticCategory.LEXICAL, Severity.ERROR, "lexical error: problem"),
        (DiagnosticCategory.SYNTAX, Severity.ERROR, "syntax error: problem\nFound: end of input"),
        (DiagnosticCategory.GENERATION, Severity.ERROR, "generation error: problem"),
        (DiagnosticCategory.OPERATIONAL, Severity.ERROR, "operational error: problem"),
    ],
)
def test_formats_categories_without_source_or_expected_labels(
    category: DiagnosticCategory, severity: Severity, expected: str
) -> None:
    diagnostic = Diagnostic(f"{category}.problem", category, "problem", severity)

    assert format_diagnostic(diagnostic) == expected


@pytest.mark.parametrize(
    ("text", "start", "end", "location", "displayed_line", "underline"),
    [
        ("before\r\nfirst\rsecond", 10, 16, "2:3", "first", "  ^^^"),
        ("one\r\nnext", 4, 5, "1:5", "one", "   ^"),
        ("\tα\tz", 1, 3, "1:2", "    α   z", "    ^^^^"),
        ("\x1b\t\x9bX", 2, 3, "1:3", r"\x1b    \x9bX", "        ^^^^"),
        ("abc", 3, 3, "1:4", "abc", "   ^"),
        ("x\t", 2, 2, "1:3", "x   ", "    ^"),
        ("x\r\n", 3, 3, "2:1", "", "^"),
        ("", 0, 0, "1:1", "", "^"),
    ],
)
def test_aligns_carets_with_first_displayed_source_line(
    text: str, start: int, end: int, location: str, displayed_line: str, underline: str
) -> None:
    source = SourceText(text)
    span = SourceSpan(source, source.position_at(start), source.position_at(end))
    diagnostic = Diagnostic("grammar.example", DiagnosticCategory.GRAMMAR, "problem", span=span)

    assert format_diagnostic(diagnostic) == (
        f"<string>:{location}: grammar error: problem\n\n{displayed_line}\n{underline}"
    )


def test_escapes_input_in_all_display_fields() -> None:
    source = SourceText("x\x00", "file\x1b\n.bnf")
    span = SourceSpan(source, source.position_at(1), source.position_at(2))
    diagnostic = Diagnostic(
        "lexical.unrecognized",
        DiagnosticCategory.LEXICAL,
        "unexpected\r\ncharacter\u202e",
        span=span,
        expected=("<value\x07>",),
        found='"\\\n\r\t\x9b',
    )

    assert format_diagnostic(diagnostic) == "\n".join(
        (
            r"file\x1b\n.bnf:1:2: lexical error: unexpected\r\ncharacter\u202e",
            "",
            r"x\x00",
            " ^^^^",
            r"Expected: <value\x07>",
            r'Found: "\"\\\n\r\t\x9b"',
        )
    )


@pytest.mark.parametrize(("found", "expected"), [(None, "Found: end of input"), ("", 'Found: ""')])
def test_distinguishes_end_of_input_from_empty_found_value(
    found: str | None, expected: str
) -> None:
    source = SourceText("value\n", "<stdin>")
    eof = source.position_at(len(source.text))
    diagnostic = Diagnostic(
        "syntax.unexpected_input",
        DiagnosticCategory.SYNTAX,
        "unexpected input",
        span=SourceSpan(source, eof, eof),
        expected=('";"',),
        found=found,
    )

    assert format_diagnostic(diagnostic) == (
        f'<stdin>:2:1: syntax error: unexpected input\n\n\n^\nExpected: ";"\n{expected}'
    )


def test_formatting_leaves_records_streams_and_environment_untouched(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    source = SourceText("\tvalue", "/nonexistent/program.bnf")
    span = SourceSpan(source, source.position_at(1), source.position_at(6))
    diagnostic = Diagnostic(
        "grammar.warning",
        DiagnosticCategory.GRAMMAR,
        "check this",
        Severity.WARNING,
        span,
        ("<value>", "<value>"),
    )
    snapshot = replace(diagnostic)

    def forbid_environment_access(*args: object, **kwargs: object) -> NoReturn:
        raise AssertionError("Formatting accessed the filesystem or terminal")

    with monkeypatch.context() as patch:
        patch.setattr("builtins.open", forbid_environment_access)
        patch.setattr("io.open", forbid_environment_access)
        patch.setattr("os.stat", forbid_environment_access)
        patch.setattr("os.isatty", forbid_environment_access)
        formatted = format_diagnostic(diagnostic)

    assert formatted == (
        "/nonexistent/program.bnf:1:2: grammar warning: check this\n\n"
        "    value\n"
        "    ^^^^^\n"
        "Expected: <value>"
    )
    assert capsys.readouterr() == ("", "")
    assert diagnostic == snapshot
    assert source.text == "\tvalue"
