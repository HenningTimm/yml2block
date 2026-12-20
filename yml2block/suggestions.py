"""This file contains suggestions on how to fix certain lint violations."""

from difflib import SequenceMatcher


def identify_entry(list_item, tsv_keyword):
    """Get a human-readable identifier for the entry."""
    try:
        if tsv_keyword == "controlledVocabulary":
            return list_item["DatasetField"]
        else:
            return list_item["name"]
    except KeyError:
        return f"{list_item[:10]}[...]"


def fix_keywords_valid(keywords, permissible_keywords, required_keywords):
    """Suggest closest matching keyword."""
    additional_keywords = set(keywords) - set(permissible_keywords)
    message = []

    for kw in additional_keywords:
        matches = []
        for pkw in permissible_keywords:
            diff = SequenceMatcher(None, kw, pkw)
            matches.append((diff.ratio(), pkw))
        best_ratio, best_match = max(matches, key=lambda x: x[0])
        if best_ratio > 0.5:
            message.append(f"Invalid Keyword '{kw}'. Did you mean '{best_match}'?")
        else:
            message.append(
                f"Invalid Keyword '{kw}'. Valid Keywords are: '{permissible_keywords}'"
            )

    missing_keywords = set(required_keywords) - set(keywords)
    if missing_keywords:
        message.extend([f"Missing required keyword: '{kw}'" for kw in missing_keywords])
    return "; ".join(message)


def fix_keys_valid(key, list_item, tsv_keyword, permissible):
    """Find closest matching keyword name."""
    matches = []
    for pk in permissible:
        diff = SequenceMatcher(None, key, pk)
        matches.append((diff.ratio(), pk))

    best_ratio, best_match = max(matches, key=lambda x: x[0])

    name = identify_entry(list_item, tsv_keyword)
    message = [f"Invalid key '{key}' present for '{name}' in block '{tsv_keyword}'."]
    if best_ratio > 0.5:
        message.append(f"Did you mean '{best_match}'?")
    return " ".join(message)


def fix_required_keys_present(missing_keys, list_item, tsv_keyword):
    """Return list of missing keys."""
    name = identify_entry(list_item, tsv_keyword)
    return f"Missing keys '{missing_keys}' for '{name}' in block '{tsv_keyword}'."


BLOCK_HEADERS = ("#metadataBlock", "#datasetField", "#controlledVocabulary")


def _section_headers(full_file):
    """Return (line number, header) for every line starting with '#'."""
    lines = full_file.splitlines() if isinstance(full_file, str) else full_file
    return [
        (line_no, line.split("\t", 1)[0].strip())
        for line_no, line in enumerate(lines, 1)
        if line.startswith("#")
    ]


def fix_identify_breaking_points(full_file, break_points):
    """Suggest fixes for too little or too many detected blocks."""
    headers = _section_headers(full_file)
    found = ", ".join(f"'{name}' (line {line_no})" for line_no, name in headers)
    match len(break_points):
        case 0:
            return (
                "No line starts with '#', so no blocks were found. A metadata block "
                "TSV has sections that start with '#metadataBlock' and "
                "'#datasetField', optionally followed by '#controlledVocabulary'. "
                "Is this the right file?"
            )
        case 1:
            present = {name for _, name in headers}
            missing = [h for h in BLOCK_HEADERS[:2] if h not in present]
            return (
                f"Only one block header found: {found}. At least '#metadataBlock' "
                "and '#datasetField' are required; missing: "
                + ", ".join(f"'{h}'" for h in missing)
                + "."
            )
        case 2 | 3:
            raise ValueError(
                f"{len(break_points)} blocks can be split and need no suggestion."
            )
        case _:
            message = [f"Found {len(headers)} block headers, expected 2 or 3: {found}."]
            for name in BLOCK_HEADERS:
                lines = [line_no for line_no, n in headers if n == name]
                if len(lines) > 1:
                    message.append(
                        f"'{name}' appears {len(lines)} times (lines "
                        + ", ".join(map(str, lines))
                        + "); each block header may only appear once."
                    )
            unknown = [
                (line_no, name)
                for line_no, name in headers
                if name not in BLOCK_HEADERS
            ]
            for line_no, name in unknown:
                message.append(
                    f"Line {line_no} starts with '#' but '{name}' is not a block "
                    "header. Remove the '#' or move the text out of the first column."
                )
            return " ".join(message)
