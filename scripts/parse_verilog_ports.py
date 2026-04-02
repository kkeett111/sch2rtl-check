#!/usr/bin/env python3
"""
Parse Verilog/SystemVerilog source files to extract module port declarations.

Usage:
    python parse_verilog_ports.py <verilog_dir_or_file> [options]

Options:
    --top <module>      Top-level module name (auto-detect if not specified)
    --recursive         Include sub-module ports
    --output <file>     Output file (default: stdout)
    --format json|csv|txt  Output format (default: json)
"""

import argparse
import json
import os
import re
import sys


def parse_verilog_file(filepath):
    """Parse a single Verilog file and extract module port declarations."""
    with open(filepath, 'r', encoding='utf-8', errors='ignore') as f:
        content = f.read()

    modules = {}

    # Remove comments
    content_nc = re.sub(r'//.*?$', '', content, flags=re.MULTILINE)
    content_nc = re.sub(r'/\*.*?\*/', '', content_nc, flags=re.DOTALL)

    # Find module declarations
    # Pattern: module <name> ( ... );
    # or: module <name> #( ... ) ( ... );
    mod_pattern = re.compile(
        r'module\s+(\w+)\s*'
        r'(?:#\s*\(.*?\)\s*)?'  # optional parameters
        r'\((.*?)\)\s*;',
        re.DOTALL
    )

    for match in mod_pattern.finditer(content_nc):
        mod_name = match.group(1)
        port_block = match.group(2)

        ports = []

        # Parse ANSI-style port declarations (direction type [width] name)
        port_pattern = re.compile(
            r'(input|output|inout)\s+'
            r'(?:(wire|reg)\s+)?'
            r'(?:(signed)\s+)?'
            r'(?:\[([^\]]+)\]\s+)?'
            r'(\w+)'
        )

        for pm in port_pattern.finditer(port_block):
            direction = pm.group(1)
            port_type = pm.group(2) or 'wire'
            signed = pm.group(3) or ''
            width_str = pm.group(4) or ''
            name = pm.group(5)

            # Calculate width
            width = 1
            if width_str:
                # Try to evaluate simple expressions like "3:0" -> 4 bits
                wm = re.match(r'(\d+)\s*:\s*(\d+)', width_str)
                if wm:
                    width = abs(int(wm.group(1)) - int(wm.group(2))) + 1

            ports.append({
                'name': name,
                'direction': direction,
                'type': port_type,
                'width': width,
                'width_str': f'[{width_str}]' if width_str else '',
                'signed': bool(signed),
            })

        modules[mod_name] = {
            'file': os.path.basename(filepath),
            'filepath': filepath,
            'ports': ports,
            'port_count': len(ports),
        }

    return modules


def parse_directory(dirpath, extensions=('.v', '.sv', '.vh', '.svh')):
    """Parse all Verilog files in a directory."""
    all_modules = {}
    for fname in sorted(os.listdir(dirpath)):
        if not any(fname.endswith(ext) for ext in extensions):
            continue
        # Skip testbench files
        if fname.startswith('tb_') or fname.startswith('virtual_'):
            continue
        filepath = os.path.join(dirpath, fname)
        if os.path.isfile(filepath):
            modules = parse_verilog_file(filepath)
            all_modules.update(modules)
    return all_modules


def find_top_module(modules):
    """Find the likely top-level module (instantiated by no other module)."""
    all_names = set(modules.keys())
    instantiated = set()

    for mod_info in modules.values():
        filepath = mod_info['filepath']
        with open(filepath, 'r', encoding='utf-8', errors='ignore') as f:
            content = f.read()
        # Find instantiation patterns: module_name instance_name (
        for name in all_names:
            pattern = re.compile(r'\b' + re.escape(name) + r'\s+\w+\s*\(')
            if pattern.search(content):
                instantiated.add(name)

    top_candidates = all_names - instantiated
    # Prefer modules with common top-level names
    for candidate in ['sx_top', 'top', 'pd_top', 'fpga_top', 'main']:
        if candidate in top_candidates:
            return candidate
    return top_candidates.pop() if top_candidates else None


def categorize_port(name):
    """Categorize a port by its name."""
    name_upper = name.upper()
    if any(kw in name_upper for kw in ['CLK', 'CLOCK']):
        return 'clock_reset'
    if any(kw in name_upper for kw in ['RST', 'RESET']):
        return 'clock_reset'
    if 'SEL' in name_upper and not 'CHSEL' in name_upper:
        return 'board_select'
    if any(kw in name_upper for kw in ['RS422', 'UART', '1553']):
        return 'serial_comm'
    if name_upper.startswith('CON_'):
        return 'control_output'
    if 'ACQ' in name_upper:
        return 'acquisition'
    if any(kw in name_upper for kw in ['SPI', 'SCLK', 'MISO', 'MOSI', 'BUSY',
                                        'CONV', 'ADSPI', 'LSX_ACQ', 'ADC']):
        return 'spi_adc'
    if 'DS18B20' in name_upper:
        return 'sensor'
    if any(kw in name_upper for kw in ['JTAG', 'TDI', 'TDO', 'TMS', 'TCK']):
        return 'debug'
    if 'STATUS' in name_upper:
        return 'status'
    return 'other'


def output_results(modules, top_name, fmt, recursive, outfile=None):
    """Output results in requested format."""
    if top_name and top_name in modules:
        if recursive:
            target_modules = modules
        else:
            target_modules = {top_name: modules[top_name]}
    else:
        target_modules = modules

    # Build categorized port list for top module
    if top_name and top_name in modules:
        top_ports = modules[top_name]['ports']
        categorized = {}
        for port in top_ports:
            cat = categorize_port(port['name'])
            categorized.setdefault(cat, []).append(port)
    else:
        categorized = {}

    output_data = {
        'top_module': top_name,
        'total_modules': len(target_modules),
        'modules': {},
        'top_ports_categorized': categorized,
    }

    for mod_name, mod_info in target_modules.items():
        output_data['modules'][mod_name] = {
            'file': mod_info['file'],
            'port_count': mod_info['port_count'],
            'ports': mod_info['ports'],
        }

    out = open(outfile, 'w', encoding='utf-8') if outfile else sys.stdout

    if fmt == 'json':
        json.dump(output_data, out, indent=2, ensure_ascii=False)
        out.write('\n')
    elif fmt == 'csv':
        out.write('module,port_name,direction,width,category\n')
        for mod_name, mod_info in target_modules.items():
            for port in mod_info['ports']:
                cat = categorize_port(port['name'])
                out.write(f"{mod_name},{port['name']},{port['direction']},"
                          f"{port['width']},{cat}\n")
    else:  # txt
        for mod_name, mod_info in target_modules.items():
            out.write(f"=== {mod_name} ({mod_info['file']}) ===\n")
            for port in mod_info['ports']:
                dir_str = port['direction'].ljust(6)
                width_str = port['width_str'].ljust(8) if port['width_str'] else '        '
                out.write(f"  {dir_str} {width_str} {port['name']}\n")
            out.write('\n')

    if outfile:
        out.close()
        print(f"Output written to {outfile}", file=sys.stderr)


def main():
    parser = argparse.ArgumentParser(description='Parse Verilog files for module ports')
    parser.add_argument('path', help='Verilog file or directory')
    parser.add_argument('--top', help='Top-level module name')
    parser.add_argument('--recursive', action='store_true',
                        help='Include sub-module ports')
    parser.add_argument('--output', '-o', help='Output file')
    parser.add_argument('--format', '-f', choices=['json', 'csv', 'txt'], default='json')

    args = parser.parse_args()

    if os.path.isfile(args.path):
        modules = parse_verilog_file(args.path)
    elif os.path.isdir(args.path):
        modules = parse_directory(args.path)
    else:
        print(f"Error: {args.path} not found", file=sys.stderr)
        sys.exit(1)

    top_name = args.top or find_top_module(modules)
    if top_name:
        print(f"Top module: {top_name}", file=sys.stderr)

    output_results(modules, top_name, args.format, args.recursive, args.output)


if __name__ == '__main__':
    main()
