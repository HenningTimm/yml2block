#!/usr/bin/env python
"""Convert a yaml definition of a dataverse metadata schema into a metadata block understood by dataverse.

https://guides.dataverse.org/en/latest/admin/metadatacustomization.html
"""

import os
import sys
import click
import glob

from collections import defaultdict

from yml2block import validation
from yml2block import output
from yml2block import rules
from yml2block import tsv_input
from yml2block import yaml_input

from yml2block.rules import Level, LintConfig


class ViolationsByFile:
    """Collect lint violations grouped by files."""

    def __init__(self):
        """Initialize empty violation collection."""
        self.violations = defaultdict(list)

    def add(self, file_path, violation):
        """Add a single violation for the given file path."""
        self.violations[file_path].append(violation)

    def extend(self, violation_list):
        """Extend the violation collection by an iterable of filename, violation tuples."""
        for file_path, violation in violation_list:
            self.add(file_path, violation)

    def extend_for(self, file_path, violation_list):
        """Extend violation list for a given file."""
        for violation in violation_list:
            self.add(file_path, violation)

    def items(self):
        """Get mapping of file names to violation lists."""
        yield from self.violations.items()

    def __len__(self):
        """Return number of files with errors."""
        return len(self.violations)

    def total_violations(self):
        """Return total number of violated lints."""
        return sum([len(vl) for vl in self.violations.entries()])

    def __iter__(self):
        """Iterate over violations and max severity level per file."""
        for filename, violations in self.violations.items():
            yield (filename, violations, self.max_severity(filename))

    def max_severity(self, file_path):
        """Get the highest error severity level for the file and Level.NONE
        if the file has no violations.
        """
        try:
            violation_list = self.violations[file_path]
            if len(violation_list) == 0:
                # Catch empty violation lists for well-behaved files
                return Level.NONE
            else:
                return min(violation_list, key=lambda x: x.level).level
        except KeyError:
            print(f"The file {file_path} is not present in this list of files.")
            raise

    def safe_conversion_possible(self, file_path, strict=False):
        """Check if the file can be safely converted."""

        max_severity = self.max_severity(file_path)

        match max_severity:
            case Level.NONE:
                return True
            case Level.WARNING:
                return False if strict else True
            case Level.ERROR:
                return False
            case _:
                raise ValueError(f"Unexpected severity level {max_severity}.")


def guess_input_type(input_path):
    """Guess the input type from the file name."""
    _, ext = os.path.splitext(input_path)
    ext = ext.lower()
    if ext == ".tsv":
        return ("tsv", [])
    elif ext == ".csv":
        return (
            "csv",
            [
                rules.LintViolation(
                    Level.WARNING,
                    "guess_input_type",
                    f"Invalid file extension '{ext}'. Will be treated as tsv. Currently non-tab separators are not supported.",
                )
            ],
        )
    elif ext in (".yml", ".yaml"):
        return ("yaml", [])
    else:
        return (
            False,
            [
                rules.LintViolation(
                    Level.ERROR,
                    "guess_input_type",
                    f"Invalid file extension '{ext}'. Only .tsv and .yaml/.yml files are supported.",
                )
            ],
        )


def return_violations(lint_violations, warn_ec, verbose):
    """Print lint violations and exit with the resulting error code."""

    if len(lint_violations) == 0:
        if verbose:
            print("\nAll Checks passed! 🎉\n\n")
        sys.exit(0)
    else:
        max_severity = None
        for file_path, violations, file_max_severity in lint_violations:
            if (max_severity is None) or (file_max_severity < max_severity):
                max_severity = file_max_severity
            print()
            print(file_path)
            print(100 * "-")
            if violations:
                print(f"A total of {len(violations)} lint(s) failed.")
                print(f"Highest error level was '{max_severity.name}'")
                for violation in violations:
                    print(violation)
            else:
                print(f"All checks passed for {file_path}! 🎉")

        if max_severity == Level.ERROR:
            print("Errors detected. File(s) cannot safely be converted.")
            sys.exit(1)
        elif max_severity == Level.WARNING:
            print("Warnings detected. File(s) can probably not be safely converted.")
            sys.exit(warn_ec)
        elif max_severity == Level.NONE:
            print("\nAll Checks passed! 🎉 Safe conversion is possible.\n\n")
            sys.exit(0)
        else:
            sys.exit(1)


@click.group()
def main():
    """Provide a central entry point for click group."""
    ...


@main.command()
@click.argument("file_paths", nargs=-1, type=click.Path())
@click.option("--error", "-e", multiple=True, help="Lints to treat as errors.")
@click.option("--warn", "-w", multiple=True, help="Lints to treat as warnings.")
@click.option("--skip", "-s", multiple=True, help="Lints to skip entirely.")
@click.option(
    "--warn-ec", default=0, help="Error code used for lint warnings. Default: 0"
)
@click.option("--verbose", "-v", count=True, help="Print performed checks to stdout.")
def check(file_paths, error, warn, skip, warn_ec, verbose):
    """Lint and validate one or multiple (yml or tsv) metadata block file(s).

    Input paths can be one or multiple file names or glob patterns.
    Loads the input file and performs a series of checks defined in the rules.py module.
    This call does not generate any output files.
    If error/ lint violations are detected, a non-zero return code is returned.
    If all lints pass, the return code is zero.

    Nore that this command can be used to provide a stand-alone linter.
    During conversion using the yml2block convert subcommand the same checks
    are also performed.
    """
    lint_violations = ViolationsByFile()
    lint_conf = LintConfig.from_cli_args(error, warn, skip)

    # Unpack all file paths as glob patterns
    file_paths = [path for fp in file_paths for path in glob.glob(fp)]

    # Return early with an error, if no files are found
    if not file_paths:
        print("No files found at path. No check was performed.")
        sys.exit(1)

    if verbose:
        print(f"Checking the following files: {file_paths}\n")

    for file_path in file_paths:
        if verbose:
            print(f"\n{80*'-'}\nChecking input file: {file_path}\n{80*'-'}")

        input_type, file_ext_violations = guess_input_type(file_path)
        lint_violations.extend_for(file_path, file_ext_violations)

        if input_type == "yaml":
            # This call invokes yaml validation internally
            _data, _longest_row, file_lint_violations = yaml_input.read_yaml(
                file_path, lint_conf, verbose
            )
        elif input_type in ("tsv", "csv"):
            data, tsv_parsing_violations = tsv_input.read_tsv(file_path)
            lint_violations.extend_for(file_path, tsv_parsing_violations)
            _longest_row, file_lint_violations = validation.validate_yaml(
                data, lint_conf, verbose
            )
        else:
            file_lint_violations = []

        lint_violations.extend_for(file_path, file_lint_violations)

    return_violations(lint_violations, warn_ec, verbose)


@main.command()
@click.argument("file_path")
@click.option("--error", "-e", multiple=True, help="Lints to treat as errors.")
@click.option("--warn", "-w", multiple=True, help="Lints to treat as warnings.")
@click.option("--skip", "-s", multiple=True, help="Lints to skip entirely.")
@click.option(
    "--warn-ec", default=0, help="Error code used for lint warnings. Default: 0"
)
@click.option(
    "--strict",
    is_flag=True,
    help="Fail conversion, if warnings are present. Default: false",
)
@click.option("--verbose", "-v", count=True, help="Print performed checks to stdout.")
@click.option(
    "--outfile", "-o", nargs=1, help="Path to where the output file will be written."
)
def convert(file_path, error, warn, skip, warn_ec, strict, verbose, outfile):
    """Convert Dataverse metadata blocks between YAML and TSV.

    The input suffix determines the direction. By default the validated output
    is written next to the input, with a .tsv or .yml suffix.

    To only run the checks as a standalone linter, please use the yml2block check
    subcommand instead.
    """
    # Return early with an error, if no files are found
    if not file_path:
        print("No file found at path. Nothing to convert.")
        sys.exit(1)

    if verbose:
        print(f"Checking input file: {file_path}\n\n")

    lint_violations = ViolationsByFile()
    lint_conf = LintConfig.from_cli_args(error, warn, skip)

    input_type, file_ext_violations = guess_input_type(file_path)
    lint_violations.extend_for(file_path, file_ext_violations)

    if outfile is None:
        path, _ext = os.path.splitext(file_path)
        outfile = path + (".tsv" if input_type == "yaml" else ".yml")
        if input_type in ("tsv", "csv") and os.path.exists(outfile):
            raise click.ClickException(
                f"{outfile} already exists. Specify an output with -o."
            )
    if os.path.exists(outfile) and os.path.samefile(file_path, outfile):
        raise click.ClickException("Input and output must be different files.")

    if input_type == "yaml":
        # This call invokes YAML validation internally
        data, longest_row, file_lint_violations = yaml_input.read_yaml(
            file_path, lint_conf, verbose
        )
    elif input_type in ("tsv", "csv"):
        data, tsv_parsing_violations = tsv_input.read_tsv(file_path)
        lint_violations.extend_for(file_path, tsv_parsing_violations)
        longest_row, file_lint_violations = validation.validate_yaml(
            data, lint_conf, verbose
        )
    else:
        file_lint_violations = []
        longest_row = 0

    lint_violations.extend_for(file_path, file_lint_violations)

    if input_type and lint_violations.safe_conversion_possible(file_path, strict):
        if input_type == "yaml":
            output.write_metadata_block(data, outfile, longest_row, verbose)
        else:
            output.write_yaml(data, outfile, verbose)
    else:
        print("No output file was written.")

    return_violations(lint_violations, warn_ec, verbose)


if __name__ == "__main__":
    main()
