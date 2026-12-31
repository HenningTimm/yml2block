import sys

from ruamel.yaml import YAML


def write_yaml(metadata, output_path, verbose):
    """Write ordered metadata without the parser's source locations."""
    if verbose:
        print(f"Writing output file to: {output_path}")

    blocks = {
        name: [{key: entry.value for key, entry in row.items()} for row in rows]
        for name, rows in metadata.items()
    }
    yaml = YAML()
    yaml.indent(mapping=2, sequence=4, offset=2)
    with open(output_path, "w", encoding="utf-8") as out_file:
        yaml.dump(blocks, out_file)


def write_metadata_block(yml_metadata, output_path, longest_line, verbose):
    """Write a validated nested dictionary of yml_metadata into
    a dataverse tsv metadata block file.
    """
    if verbose:
        print(f"Writing output file to: {output_path}")

    with open(output_path, "w", encoding="utf-8") as out_file:
        for bn, content in yml_metadata.items():
            block_name = f"#{bn}"
            block_headers = []
            block_lines = []

            for block_line in content:
                for key in block_line.keys():
                    if key not in block_headers:
                        block_headers.append(key)

            for block_line in content:
                new_line = [""]

                for key in block_headers:
                    if key not in block_line:
                        new_line.append("")
                        continue

                    entry = block_line[key]

                    value = entry.value
                    # TODO: Consider screening for True, False, None
                    # before and replace them.
                    if value is True:
                        # This catches all value that YAML considers truthy
                        # and are `true`
                        new_line.append("TRUE")
                    elif value is False:
                        # This catches all value that YAML considers truthy
                        # and are `false`
                        new_line.append("FALSE")
                    elif value is None:
                        # This catches empty values, which yaml reports
                        # as a Python None
                        new_line.append("")
                    elif value == "":
                        # Quoted empty strings in YAML are valid values and
                        # must produce an empty TSV cell without shifting columns.
                        new_line.append("")
                    elif str(value):
                        # This could be more specific using int() and float()
                        # The conversion of `value` to a string happens to
                        # catch `0` values, which evaluate to `False` under
                        # the python `bool()` function.
                        new_line.append(str(value))
                    else:
                        # This should never happend
                        print(f"Invalid entry '{value}'", file=sys.stderr)

                # Pad new lines to longest column
                if len(new_line) < longest_line:
                    new_line.extend([""] * (longest_line - len(new_line)))

                block_lines.append("\t".join(new_line))

            block_header_fragments = [block_name] + block_headers
            # Pad header to longest column
            if len(block_header_fragments) < longest_line:
                block_header_fragments.extend(
                    [""] * (longest_line - len(block_header_fragments))
                )
            block_header = "\t".join(block_header_fragments)

            print(block_header, file=out_file)
            print("\n".join(block_lines), file=out_file)
