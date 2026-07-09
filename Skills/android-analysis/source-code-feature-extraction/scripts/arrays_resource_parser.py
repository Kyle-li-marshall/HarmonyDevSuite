#!/usr/bin/env python3
"""Parse Android arrays.xml resource files into a structured JSON catalog.

Extracts string-array entries (name → items) and integer-array entries
(name → values) from all arrays.xml files found under the source directory.
These arrays are used by ListPreference entries/entryValues attributes.
"""

import json
import os
import sys
import xml.etree.ElementTree as ET


def parse_arrays_xml(filepath):
    """Parse a single arrays.xml file and return dict of arrays."""
    arrays = {}
    try:
        tree = ET.parse(filepath)
        root = tree.getroot()
    except ET.ParseError:
        return arrays

    for elem in root:
        tag = elem.tag
        # Strip namespace if present
        if '}' in tag:
            tag = tag.split('}', 1)[1]

        name = elem.get('name', '')
        if not name:
            continue

        items = []
        for child in elem:
            child_tag = child.tag
            if '}' in child_tag:
                child_tag = child_tag.split('}', 1)[1]
            if child_tag == 'item':
                text = child.text or ''
                items.append(text.strip())

        if items:
            array_type = 'string-array' if tag == 'string-array' else 'integer-array' if tag == 'integer-array' else tag
            arrays[name] = {
                'type': array_type,
                'items': items,
                'source_file': filepath
            }

    return arrays


def find_arrays_xml_files(source_dir):
    """Find all arrays.xml files under values/ directories."""
    arrays_files = []
    for root, dirs, files in os.walk(source_dir):
        for f in files:
            if f == 'arrays.xml':
                arrays_files.append(os.path.join(root, f))
    return arrays_files


def main():
    if len(sys.argv) < 3:
        print("Usage: arrays_resource_parser.py <android_source_dir> <output_dir>")
        sys.exit(1)

    source_dir = sys.argv[1]
    output_dir = sys.argv[2]

    arrays_files = find_arrays_xml_files(source_dir)
    print(f"Found {len(arrays_files)} arrays.xml files:")
    for f in arrays_files:
        print(f"  {f}")

    all_arrays = {}
    for filepath in arrays_files:
        arrays = parse_arrays_xml(filepath)
        for name, data in arrays.items():
            all_arrays[name] = data

    output_file = os.path.join(output_dir, 'arrays_catalog.json')
    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump(all_arrays, f, indent=2, ensure_ascii=False)

    print(f"\nArrays catalog written to: {output_file}")
    print(f"Total string-array entries: {len([k for k, v in all_arrays.items() if v['type'] == 'string-array'])}")
    print(f"Total integer-array entries: {len([k for k, v in all_arrays.items() if v['type'] == 'integer-array'])}")
    print(f"Total array entries: {len(all_arrays)}")


if __name__ == '__main__':
    main()