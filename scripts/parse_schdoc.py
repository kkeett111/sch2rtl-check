#!/usr/bin/env python3
"""
Parse Altium Designer SchDoc files to extract net/signal names.
SchDoc files are OLE2 compound documents; signal names are embedded as
ASCII/UTF-8 text in the FileHeader stream.

Usage:
    python parse_schdoc.py <schematic_dir_or_file> [options]

Options:
    --output <file>     Output file (default: stdout)
    --format json|csv|txt  Output format (default: json)
    --filter <prefix>   Only include signals matching prefix
    --module <name>     Only parse files matching module name
    --exclude-random    Exclude random-looking 8-char strings (Altium UIDs)
    --group             Group signals by category
"""

import argparse
import json
import os
import re
import sys

# Signal categories for grouping
SIGNAL_CATEGORIES = {
    'clock_reset': r'(?i)(CLK|RST|POR|SRST|BOOT)',
    'board_select': r'(?i)(SEL|VSEL)',
    'serial_comm': r'(?i)(UART|RS422|RS485|I1553|IHS|LVDS)',
    'control_output': r'(?i)(CON_|OC[0-9]_|CTL_|CTRL_)',
    'acquisition': r'(?i)(ACQ|_ACQ)',
    'spi_adc': r'(?i)(SPI|ADC|ADS|SCLK|MISO|MOSI|BUSY|CONV|CS[0-9])',
    'sensor': r'(?i)(DS18|TEMP|THERM)',
    'debug': r'(?i)(JTAG|TDI|TDO|TMS|TCK|ITC)',
    'ddr_memory': r'(?i)(DDR|PSDDR|DQ[0-9S]|DM[0-9]|CKE|ODT|RAS|CAS|WE_B)',
    'power': r'(?i)(VCC|VDD|GND|PEN|VREF)',
    'qspi_flash': r'(?i)(QSPI)',
}

# Pattern to detect random Altium UIDs (8+ uppercase letters, no vowel patterns)
RANDOM_UID_PATTERN = re.compile(r'^[A-Z]{8,}$')


def is_random_uid(name):
    """Heuristic: detect Altium-generated random UIDs."""
    if not RANDOM_UID_PATTERN.match(name):
        return False
    # Check vowel ratio - real signal names have some structure
    vowels = sum(1 for c in name if c in 'AEIOU')
    ratio = vowels / len(name)
    # Random strings tend to have ~19% vowels (5/26), real names vary more
    # But this is imperfect, so also check for known patterns
    if any(kw in name for kw in ['SOC', 'ADC', 'SPI', 'ACQ', 'CON', 'DDR',
                                   'UART', 'JTAG', 'CLK', 'RST', 'SEL',
                                   'DS18', 'MUX', 'OUT', 'BUS', 'DIN',
                                   'HPD', 'FPD', 'ZHD', 'ZD', 'POR']):
        return False
    return len(name) >= 8


def categorize_signal(name):
    """Categorize a signal name."""
    for category, pattern in SIGNAL_CATEGORIES.items():
        if re.search(pattern, name):
            return category
    return 'other'


def parse_schdoc(filepath, exclude_random=True):
    """Parse a single SchDoc file and extract net/signal names."""
    try:
        import olefile
    except ImportError:
        print("Error: olefile not installed. Run: pip install olefile", file=sys.stderr)
        sys.exit(1)

    signals = set()
    try:
        ole = olefile.OleFileIO(filepath)
        for stream in ole.listdir():
            stream_path = '/'.join(stream)
            data = ole.openstream(stream_path).read()
            text = data.decode('utf-8', errors='ignore')

            # Extract net names, designators, pin names
            nets = re.findall(
                r'(?:Name|NetName|Text|Designator)=([A-Za-z0-9_\[\]#]+)',
                text
            )
            for net in nets:
                # Skip trivial values
                if net in ('0', '1', 'True', 'False', 'GND', 'VCC', 'NC'):
                    continue
                if len(net) < 2:
                    continue
                # Skip Altium metadata fields
                if net in ('Component', 'ComponentKind', 'ComponetKind',
                           'Designator', 'Comment', 'Value',
                           'DocumentName', 'DocumentNumber',
                           'DocumentFullPathAndName', 'Rule',
                           'SheetNumber', 'SheetTotal', 'Title',
                           'Author', 'Engineer', 'Organization',
                           'CurrentDate', 'CurrentTime', 'Date', 'Time',
                           'Created', 'ModifiedDate', 'Revision',
                           'Address1', 'Address2', 'Address3', 'Address4',
                           'CompanyName', 'DrawnBy', 'CheckedBy',
                           'ApprovedBy', 'ProjectName', 'ImagePath',
                           'PinUniqueId', 'New',
                           'ComponentLink1Description', 'ComponentLink1URL',
                           'ComponentLink2Description', 'ComponentLink2URL',
                           'Datasheet', 'Manufacturer', 'Manufacturer_Name',
                           'Application_BuildNumber', 'IO', 'O', 'T',
                           'Min', 'Max', 'DQ', 'COM', 'SO', 'ET_RCL',
                           'Componet', 'Quad'):
                    continue
                if exclude_random and is_random_uid(net):
                    continue
                signals.add(net)
        ole.close()
    except Exception as e:
        print(f"Warning: Failed to parse {filepath}: {e}", file=sys.stderr)

    return signals


def parse_directory(dirpath, module_filter=None, exclude_random=True):
    """Parse all SchDoc files in a directory."""
    all_signals = {}
    for fname in sorted(os.listdir(dirpath)):
        if not fname.endswith('.SchDoc'):
            continue
        if module_filter and module_filter not in fname:
            continue
        filepath = os.path.join(dirpath, fname)
        signals = parse_schdoc(filepath, exclude_random)
        if signals:
            all_signals[fname] = sorted(signals)
    return all_signals


def output_results(results, fmt, prefix_filter=None, group=False, outfile=None):
    """Output results in requested format."""
    # Flatten all signals
    all_signals = set()
    for signals in results.values():
        all_signals.update(signals)

    if prefix_filter:
        all_signals = {s for s in all_signals if s.startswith(prefix_filter)}

    all_signals = sorted(all_signals)

    if group:
        grouped = {}
        for sig in all_signals:
            cat = categorize_signal(sig)
            grouped.setdefault(cat, []).append(sig)
        output_data = {
            'total_signals': len(all_signals),
            'files_parsed': list(results.keys()),
            'grouped_signals': grouped,
            'all_signals': all_signals,
        }
    else:
        output_data = {
            'total_signals': len(all_signals),
            'files_parsed': list(results.keys()),
            'per_file': results,
            'all_signals': all_signals,
        }

    out = open(outfile, 'w', encoding='utf-8') if outfile else sys.stdout

    if fmt == 'json':
        json.dump(output_data, out, indent=2, ensure_ascii=False)
        out.write('\n')
    elif fmt == 'csv':
        out.write('signal,category,source_files\n')
        for sig in all_signals:
            cat = categorize_signal(sig)
            sources = [f for f, sigs in results.items() if sig in sigs]
            out.write(f'{sig},{cat},{";".join(sources)}\n')
    else:  # txt
        for sig in all_signals:
            out.write(sig + '\n')

    if outfile:
        out.close()
        print(f"Output written to {outfile}", file=sys.stderr)


def main():
    parser = argparse.ArgumentParser(description='Parse Altium SchDoc files for signal names')
    parser.add_argument('path', help='SchDoc file or directory containing SchDoc files')
    parser.add_argument('--output', '-o', help='Output file (default: stdout)')
    parser.add_argument('--format', '-f', choices=['json', 'csv', 'txt'], default='json')
    parser.add_argument('--filter', help='Only include signals with this prefix')
    parser.add_argument('--module', help='Only parse files matching this module name')
    parser.add_argument('--exclude-random', action='store_true', default=True,
                        help='Exclude random Altium UIDs (default: True)')
    parser.add_argument('--no-exclude-random', action='store_false', dest='exclude_random')
    parser.add_argument('--group', action='store_true', help='Group signals by category')

    args = parser.parse_args()

    if os.path.isfile(args.path):
        signals = parse_schdoc(args.path, args.exclude_random)
        results = {os.path.basename(args.path): sorted(signals)}
    elif os.path.isdir(args.path):
        results = parse_directory(args.path, args.module, args.exclude_random)
    else:
        print(f"Error: {args.path} not found", file=sys.stderr)
        sys.exit(1)

    output_results(results, args.format, args.filter, args.group, args.output)


if __name__ == '__main__':
    main()
