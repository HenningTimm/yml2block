import yml2block
from click.testing import CliRunner
from ruamel.yaml import YAML


def test_basic_execution_works():
    """This test ensures that the program runs at all."""
    runner = CliRunner()
    result = runner.invoke(yml2block.__main__.main, ["--help"])
    assert result.exit_code == 0, result

    result = runner.invoke(yml2block.__main__.main, ["check", "--help"])
    assert result.exit_code == 0, result

    result = runner.invoke(yml2block.__main__.main, ["convert", "--help"])
    assert result.exit_code == 0, result


def test_minimal_valid_example_check():
    """This test ensures that a valid files do not throw errors during check."""
    runner = CliRunner()
    result = runner.invoke(
        yml2block.__main__.main, ["check", "tests/valid/minimal_working_example.yml"]
    )
    assert result.exit_code == 0, result


def test_minimal_valid_example_convert(tmp_path):
    """Round-trip YAML through the reference TSV, then back to TSV."""
    runner = CliRunner()
    path_expected = "tests/valid/minimal_working_example_expected.tsv"
    path_output = str(tmp_path / "block.tsv")
    result = runner.invoke(
        yml2block.__main__.main,
        ["convert", "tests/valid/minimal_working_example.yml", "-o", path_output],
    )
    assert result.exit_code == 0, result.stdout
    with open(path_output, "r") as converted_file, open(
        path_expected, "r"
    ) as expected_file:
        converted_tsv = converted_file.read()
        expected_tsv = expected_file.read()
        assert converted_tsv == expected_tsv
        assert len(converted_tsv) > 0
        assert len(expected_tsv) > 0

    result = runner.invoke(yml2block.__main__.main, ["convert", path_output])
    assert result.exit_code == 0, result.output
    restored = tmp_path / "block.yml"
    yaml = YAML(typ="safe")
    with open("tests/valid/minimal_working_example.yml") as original:
        assert yaml.load(restored) == yaml.load(original)

    second = tmp_path / "second.tsv"
    result = runner.invoke(
        yml2block.__main__.main, ["convert", str(restored), "-o", str(second)]
    )
    assert result.exit_code == 0, result.output
    assert second.read_text() == expected_tsv


def test_convert_invalid_tsv_does_not_write_yaml(tmp_path):
    output = tmp_path / "out.yml"
    result = CliRunner().invoke(
        yml2block.__main__.main,
        ["convert", "tests/invalid/duplicate_datasetfield_name.tsv", "-o", str(output)],
    )
    assert result.exit_code == 1
    assert not output.exists()


def test_convert_unstructured_tsv_reports_validation_error(tmp_path):
    source = tmp_path / "invalid.tsv"
    source.write_text("no block headers\n", encoding="utf-8")
    result = CliRunner().invoke(yml2block.__main__.main, ["convert", str(source)])
    assert result.exit_code == 1
    assert "No output file was written." in result.output
    assert not source.with_suffix(".yml").exists()


def test_tsv_conversion_preserves_text_and_existing_files(tmp_path):
    runner = CliRunner()
    source = tmp_path / "block.tsv"
    with open("tests/valid/minimal_working_example_expected.tsv") as example:
        text = (
            example.read()
            .replace("answer_positive", "001")
            .replace("Yes\tYes", "Yes\t是")
        )
    source.write_text(text, encoding="utf-8")
    sibling = tmp_path / "block.yml"
    sibling.write_text("existing", encoding="utf-8")
    for extra in ([], ["-o", str(source)]):
        result = runner.invoke(
            yml2block.__main__.main, ["convert", str(source), *extra]
        )
        assert result.exit_code == 1
        assert sibling.read_text() == "existing"
        assert source.read_text(encoding="utf-8") == text

    output = tmp_path / "other.yml"
    result = runner.invoke(
        yml2block.__main__.main, ["convert", str(source), "-o", str(output)]
    )
    assert result.exit_code == 0, result.output
    choice = YAML(typ="safe").load(output)["controlledVocabulary"][0]
    assert choice["identifier"] == "001"
    assert choice["Value"] == "是"


def test_duplicate_names_detected():
    """This test ensures that duplicate names are detected. (b001)"""
    runner = CliRunner()
    result = runner.invoke(
        yml2block.__main__.main,
        ["check", "tests/invalid/duplicate_datasetfield_name.yml"],
    )
    assert result.exit_code == 1, result.output

    result = runner.invoke(
        yml2block.__main__.main,
        ["check", "tests/invalid/duplicate_datasetfield_name.tsv"],
    )
    assert result.exit_code == 1, result.output


def test_duplicate_titles_detected():
    """This test ensures that duplicate titles are detected."""
    runner = CliRunner()
    result = runner.invoke(
        yml2block.__main__.main,
        ["check", "tests/invalid/duplicate_datasetfield_title.yml"],
    )
    assert result.exit_code == 1, result.output

    result = runner.invoke(
        yml2block.__main__.main,
        ["check", "tests/invalid/duplicate_datasetfield_title.tsv"],
    )
    assert result.exit_code == 1, result.output

    # Acceptable duplications are not reported as errors
    result = runner.invoke(
        yml2block.__main__.main,
        ["check", "tests/valid/duplicate_compound_titles.yml"],
    )
    assert result.exit_code == 0, result.output


def test_duplicate_top_level_key_detected():
    """This test ensures that duplicates in top-level keys are detected."""
    runner = CliRunner()
    result = runner.invoke(
        yml2block.__main__.main,
        ["check", "tests/invalid/duplicate_top-level_key.yml"],
    )
    assert result.exit_code == 1, result.output


def test_typo_in_keyword_detected():
    """This test ensures that typos in top-level keywords are detected."""
    runner = CliRunner()
    result = runner.invoke(
        yml2block.__main__.main, ["check", "tests/invalid/typo_in_keyword.yml"]
    )
    assert result.exit_code == 1, result.output

    result = runner.invoke(
        yml2block.__main__.main, ["check", "tests/invalid/typo_in_keyword.tsv"]
    )
    assert result.exit_code == 1, result.output


def test_trailing_whitespace_detected():
    """This test ensures that trailing whitespaces in keys are detected. (e004)"""
    runner = CliRunner()
    result = runner.invoke(
        yml2block.__main__.main,
        ["check", "--warn-ec 2", "tests/invalid/whitespace_in_key.yml"],
    )
    assert result.exit_code == 2, result.output

    result = runner.invoke(
        yml2block.__main__.main,
        ["check", "--warn-ec 2", "tests/invalid/whitespace_in_key.tsv"],
    )
    assert result.exit_code == 2, result.output


def test_wrong_extensions_fail():
    """Ensure that files that do not end in tsv, csv, yml or yaml fail."""
    runner = CliRunner()
    result = runner.invoke(
        yml2block.__main__.main, ["check", "tests/invalid/minimal_example.xlsx"]
    )
    assert result.exit_code == 1, result.output


def test_nested_compound_metadata():
    """Ensure nested compound metadata are detected and classified correctly."""

    runner = CliRunner()
    result = runner.invoke(
        yml2block.__main__.main, ["check", "tests/invalid/nested_compound_metadata.yml"]
    )
    assert result.exit_code == 1, result.output

    result = runner.invoke(
        yml2block.__main__.main, ["check", "tests/invalid/nested_compound_metadata.tsv"]
    )
    assert result.exit_code == 1, result.output

    result = runner.invoke(
        yml2block.__main__.main,
        ["check", "--warn-ec 2", "tests/valid/nested_compound_metadata.yml"],
    )
    assert result.exit_code == 2, result.output

    result = runner.invoke(
        yml2block.__main__.main,
        ["check", "--warn-ec 2", "tests/valid/nested_compound_metadata.tsv"],
    )
    assert result.exit_code == 2, result.output


def test_warn_flag():
    """This test ensures that the warn flag is operational."""
    runner = CliRunner()
    result = runner.invoke(
        yml2block.__main__.main,
        ["check", "tests/invalid/duplicate_datasetfield_name.yml"],
    )
    assert result.exit_code == 1, result.output

    result = runner.invoke(
        yml2block.__main__.main,
        [
            "check",
            "--warn",
            "b001",
            "--warn-ec",
            "42",
            "tests/invalid/duplicate_datasetfield_name.yml",
        ],
    )
    assert result.exit_code == 42, result.output


def test_skip_flag():
    """This test ensures that the skip flag is operational."""
    runner = CliRunner()
    result = runner.invoke(
        yml2block.__main__.main,
        ["check", "tests/invalid/duplicate_datasetfield_name.yml"],
    )
    assert result.exit_code == 1, result.output

    result = runner.invoke(
        yml2block.__main__.main,
        ["check", "--skip", "b001", "tests/invalid/duplicate_datasetfield_name.yml"],
    )
    assert result.exit_code == 0, result.output


def test_error_flag():
    """This test ensures that the error flag is operational."""
    runner = CliRunner()
    result = runner.invoke(
        yml2block.__main__.main,
        ["check", "--warn-ec 2", "tests/invalid/whitespace_in_key.yml"],
    )
    assert result.exit_code == 2, result.output

    result = runner.invoke(
        yml2block.__main__.main,
        ["check", "--error", "e004", "tests/invalid/whitespace_in_key.yml"],
    )
    assert result.exit_code == 1, result.output


def test_convert_preserves_explicit_empty_string_fields(tmp_path):
    """Ensure quoted empty strings do not shift TSV columns during conversion."""
    runner = CliRunner()
    input_file = "tests/valid/explicit_empty_string_watermark.yml"
    output_file = str(tmp_path / "watermark.tsv")
    result = runner.invoke(
        yml2block.__main__.main,
        ["convert", input_file, "-o", output_file],
    )

    assert result.exit_code == 0, result.output
    assert "Invalid entry ''" not in result.output

    with open(output_file, "r") as tsv_file:
        lines = tsv_file.readlines()

    header_idx = next(
        idx for idx, line in enumerate(lines) if line.startswith("#datasetField")
    )
    header = lines[header_idx].rstrip("\n").split("\t")
    row = lines[header_idx + 1].rstrip("\n").split("\t")

    assert len(header) == len(row)
    assert row[header.index("watermark")] == ""
    assert row[header.index("fieldType")] == "text"
    assert row[header.index("displayOrder")] == "1"

    restored = tmp_path / "restored.yaml"
    result = runner.invoke(
        yml2block.__main__.main, ["convert", output_file, "-o", str(restored)]
    )
    assert result.exit_code == 0, result.output
    field = YAML(typ="safe").load(restored)["datasetField"][0]
    assert field["watermark"] is None
    assert field["displayOrder"] == 1
    assert field["required"] is True


def test_convert_aligns_rows_to_header_order(tmp_path):
    """Ensure item key order does not shift values into wrong TSV columns."""
    input_file = "tests/valid/mixed_key_order.yml"
    output_file = tmp_path / "mixed_key_order.tsv"
    runner = CliRunner()

    result = runner.invoke(
        yml2block.__main__.main,
        ["convert", input_file, "-o", str(output_file)],
    )

    assert result.exit_code == 0, result.output
    lines = output_file.read_text().splitlines()
    header_idx = next(
        idx for idx, line in enumerate(lines) if line.startswith("#datasetField")
    )
    header = lines[header_idx].split("\t")
    row = lines[header_idx + 2].split("\t")

    assert row[header.index("name")] == "Second"
    assert row[header.index("watermark")] == "Second watermark"
    assert row[header.index("fieldType")] == "textbox"

    expected_width = len(header)
    assert expected_width > 0
    for line in lines:
        assert len(line.split("\t")) == expected_width
