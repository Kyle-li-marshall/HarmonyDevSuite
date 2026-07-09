"""
strings_resource_parser.py - Parse strings.xml and generate a structured lookup
table (strings_catalog.json) so agents don't need to read the full strings.xml
every time.

This is a pure mechanical operation with zero decision-making.

Usage:
    python strings_resource_parser.py <strings_xml_path> <output_dir>

Output:
    <output_dir>/strings_catalog.json with structure:
    {
        "strings": { "key": "value", ... },
        "string_arrays": { "key": ["value1", "value2", ...], ... },
        "plurals": { "key": { "quantity": "value", ... }, ... }
    }

Works with the AntennaPod source code structure where strings.xml is located at
ui/i18n/src/main/res/values/strings.xml, but is generic enough to handle any
Android strings.xml file.
"""

import json
import os
import sys
import xml.etree.ElementTree as ET


def parse_string_elements(root):
    """Parse all <string> elements from the XML root.

    Extracts key-value pairs from string resources. Handles:
    - Simple strings: <string name="key">value</string>
    - Strings with translatable attribute
    - Strings with formatting placeholders

    Returns:
        dict: {key: value} mapping R.string.xxx keys to human-readable values
    """
    strings = {}

    for elem in root.findall("string"):
        name = elem.get("name")
        if name is None:
            continue

        # Get the text content. Some strings may have no text (empty strings).
        # elem.text can be None for <string name="key"></string>
        value = elem.text if elem.text is not None else ""

        # Handle strings with child elements (e.g., <b>, <i> tags for rich text)
        # Concatenate all text content including tail text of children
        if len(elem) > 0:
            # Build full text by iterating through all text segments
            parts = []
            if elem.text:
                parts.append(elem.text)
            for child in elem:
                if child.text:
                    parts.append(child.text)
                if child.tail:
                    parts.append(child.tail)
            value = "".join(parts)

        strings[name] = value

    return strings


def parse_string_array_elements(root):
    """Parse all <string-array> elements from the XML root.

    Each string-array has a name attribute and contains <item> children.
    Extracts the array name and all item values.

    Returns:
        dict: {key: [value1, value2, ...]} mapping string-array keys to their items
    """
    string_arrays = {}

    for elem in root.findall("string-array"):
        name = elem.get("name")
        if name is None:
            continue

        items = []
        for item_elem in elem.findall("item"):
            # item_elem.text can be None for empty items
            item_text = item_elem.text if item_elem.text is not None else ""

            # Handle items with child elements (rich text)
            if len(item_elem) > 0:
                parts = []
                if item_elem.text:
                    parts.append(item_elem.text)
                for child in item_elem:
                    if child.text:
                        parts.append(child.text)
                    if child.tail:
                        parts.append(child.tail)
                item_text = "".join(parts)

            items.append(item_text)

        string_arrays[name] = items

    return string_arrays


def parse_plural_elements(root):
    """Parse all <plurals> elements from the XML root.

    Each plurals element has a name attribute and contains <item> children
    with quantity attributes (zero, one, two, few, many, other).

    Returns:
        dict: {key: {quantity: value, ...}} mapping plurals keys to quantity-value pairs
    """
    plurals = {}

    for elem in root.findall("plurals"):
        name = elem.get("name")
        if name is None:
            continue

        quantity_map = {}
        for item_elem in elem.findall("item"):
            quantity = item_elem.get("quantity")
            if quantity is None:
                continue

            value = item_elem.text if item_elem.text is not None else ""

            # Handle items with child elements (rich text)
            if len(item_elem) > 0:
                parts = []
                if item_elem.text:
                    parts.append(item_elem.text)
                for child in item_elem:
                    if child.text:
                        parts.append(child.text)
                    if child.tail:
                        parts.append(child.tail)
                value = "".join(parts)

            quantity_map[quantity] = value

        plurals[name] = quantity_map

    return plurals


def parse_strings_xml(strings_xml_path):
    """Parse a strings.xml file and extract all string resources.

    Args:
        strings_xml_path: Absolute or relative path to strings.xml

    Returns:
        dict with keys: "strings", "string_arrays", "plurals"
    """
    # Parse the XML file
    try:
        tree = ET.parse(strings_xml_path)
    except ET.ParseError as e:
        print(f"Error: Failed to parse XML file {strings_xml_path}")
        print(f"  ParseError: {e}")
        sys.exit(1)
    except FileNotFoundError:
        print(f"Error: File not found: {strings_xml_path}")
        sys.exit(1)

    root = tree.getroot()

    # Verify root element is <resources>
    if root.tag != "resources":
        print(f"Warning: Root element is '{root.tag}', expected 'resources'. Proceeding anyway.")

    # Parse each type of string resource
    strings = parse_string_elements(root)
    string_arrays = parse_string_array_elements(root)
    plurals = parse_plural_elements(root)

    return {
        "strings": strings,
        "string_arrays": string_arrays,
        "plurals": plurals
    }


def generate_strings_catalog(strings_xml_path, output_dir):
    """Main function: parse strings.xml and write the structured catalog.

    Args:
        strings_xml_path: path to strings.xml file
        output_dir: path to write the output strings_catalog.json

    Returns:
        None (writes file to disk)
    """
    print(f"Parsing strings.xml: {strings_xml_path}")

    # Parse the strings.xml file
    catalog = parse_strings_xml(strings_xml_path)

    # Print summary statistics
    num_strings = len(catalog["strings"])
    num_arrays = len(catalog["string_arrays"])
    num_plurals = len(catalog["plurals"])

    print(f"  Found {num_strings} string resources")
    print(f"  Found {num_arrays} string-array resources")
    print(f"  Found {num_plurals} plurals resources")

    # Add metadata to the catalog
    catalog["metadata"] = {
        "source_file": os.path.abspath(strings_xml_path),
        "total_strings": num_strings,
        "total_string_arrays": num_arrays,
        "total_plurals": num_plurals
    }

    # Ensure output directory exists
    os.makedirs(output_dir, exist_ok=True)
    output_path = os.path.join(output_dir, "strings_catalog.json")

    # Write the catalog JSON
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(catalog, f, indent=2, ensure_ascii=False)

    print(f"\nStrings catalog written to: {output_path}")
    print(f"Total entries: {num_strings + num_arrays + num_plurals}")


def main():
    if len(sys.argv) != 3:
        print("Usage: python strings_resource_parser.py <strings_xml_path> <output_dir>")
        print("  strings_xml_path: Path to the strings.xml file to parse")
        print("  output_dir: Directory to write strings_catalog.json")
        print("")
        print("Example (AntennaPod):")
        print("  python strings_resource_parser.py ui/i18n/src/main/res/values/strings.xml ./outputs")
        sys.exit(1)

    strings_xml_path = sys.argv[1]
    output_dir = sys.argv[2]

    # Validate input file exists
    if not os.path.isfile(strings_xml_path):
        print(f"Error: strings.xml file does not exist: {strings_xml_path}")
        sys.exit(1)

    generate_strings_catalog(strings_xml_path, output_dir)


if __name__ == "__main__":
    main()