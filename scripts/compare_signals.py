#!/usr/bin/env python3
"""
Compare schematic signals against RTL ports and generate a match report.

Usage:
    python compare_signals.py <signals.json> <ports.json> [options]

    Or direct mode:
    python compare_signals.py --sch-dir <altium_dir> --rtl-dir <verilog_dir> [options]

Options:
    --output <file>       Output report file (default: stdout)
    --alias-file <file>   JSON file with signal name aliases
    --ignore <pattern>    Regex pattern for signals to ignore
    --strict              Fail on any mismatch
    --xdc                 Generate XDC constraint file suggestions
"""

import argparse
import json
import os
import re
import sys


# Default alias rules: schematic_pattern -> rtl_pattern
# These are learned from real projects and can be extended
DEFAULT_ALIASES = [
    # Altium FPGA prefix removal
    (r'^SOC\d+_CON_F_(.+)$', r'CON_\1'),
    (r'^SOC\d+_CON_(.+)$', r'CON_\1'),
    # Pyrotechnic output channel naming
    (r'^S\d+_OC0_ZHD_(\d)$', r'CON_ZHD_\1'),
    (r'^S\d+_OC1_FPD_(\d)$', r'CON_FPD_\1'),
    (r'^S\d+_OC2_HPD_(\d)$', r'CON_HPD_\1'),
    # Acquisition naming (word order swap)
    (r'^SOC\d+_B(\d)_ACQ$', r'ACQ_B\1'),
    (r'^SOC\d+_ACQ_(.+)$', r'ACQ_\1'),
    (r'^S\d+_(.+)_ACQ$', r'ACQ_\1'),
    # AD7616 SPI
    (r'^S\d+_AD0SPI_SCLK_F$', r'ADSPI_SCLK'),
    (r'^S\d+_AD0SPI_C$', r'ADSPI_CS_N'),
    (r'^S\d+_AD0SPI_R$', r'ADSPI_RST_N'),
    (r'^S\d+_AD0SPI_CONV_F$', r'ADSPI_CONV'),
    (r'^S\d+_AD0SPI_BUSY_F$', r'ADSPI_BUSY'),
    (r'^S\d+_AD0SPI_MOSI_F$', r'ADSPI_MOSI'),
    (r'^S\d+_AD0SPI_MISOA_F$', r'ADSPI_MISOA'),
    (r'^S\d+_AD0SPI_MISOB_F$', r'ADSPI_MISOB'),
    # ADS1118 SPI
    (r'^SOC\d+_ADC_CLK$', r'LSX_ACQ_CLK'),
    (r'^SOC\d+_ADC_CS0#?$', r'LSX_ACQ_CS0'),
    (r'^SOC\d+_ADC_CS1#?$', r'LSX_ACQ_CS1'),
    (r'^SOC\d+_ADC_MISO$', r'LSX_ACQ_DOUT'),
    (r'^SOC\d+_ADC_MOSI$', r'LSX_ACQ_DI'),
    # DS18B20
    (r'^SOC\d+_DS18B20_CH(\d)$', r'DS18B20[\1]'),
    # RS422
    (r'^SOC\d+_IHSRS422_D4$', r'rs422_tx'),
    (r'^SOC\d+_IHSRS422_R4$', r'rs422_rx'),
    # UART
    (r'^SOC\d+_UART(\d)_TX$', r'uart\1_tx'),
    (r'^SOC\d+_UART(\d)_RX$', r'uart\1_rx'),
]


def load_aliases(alias_file=None):
    """Load alias rules from file or use defaults."""
    aliases = list(DEFAULT_ALIASES)
    if alias_file and os.path.exists(alias_file):
        with open(alias_file, 'r') as f:
            custom = json.load(f)
        for entry in custom:
            aliases.append((entry['schematic'], entry['rtl']))
    return aliases


def try_alias_match(sch_signal, rtl_ports, aliases):
    """Try to match a schematic signal to an RTL port using alias rules."""
    for sch_pattern, rtl_pattern in aliases:
        m = re.match(sch_pattern, sch_signal)
        if m:
            # Build the expected RTL name
            try:
                expected_rtl = re.sub(sch_pattern, rtl_pattern, sch_signal)
            except Exception:
                continue
            if expected_rtl in rtl_ports:
                return expected_rtl
    return None


def categorize_signal(name):
    """Categorize a signal by its name."""
    name_upper = name.upper()
    if any(kw in name_upper for kw in ['CLK', 'RST', 'POR', 'BOOT']):
        return 'clock_reset'
    if 'SEL' in name_upper:
        return 'board_select'
    if any(kw in name_upper for kw in ['UART', 'RS422', '1553', 'IHS']):
        return 'serial_comm'
    if any(kw in name_upper for kw in ['CON_', 'OC0_', 'OC1_', 'OC2_', 'CTL_']):
        return 'control_output'
    if 'ACQ' in name_upper:
        return 'acquisition'
    if any(kw in name_upper for kw in ['SPI', 'SCLK', 'MISO', 'MOSI', 'BUSY',
                                        'CONV', 'ADC', 'ADS', 'AD0', 'CS']):
        return 'spi_adc'
    if 'DS18' in name_upper:
        return 'sensor'
    if any(kw in name_upper for kw in ['JTAG', 'TDI', 'TDO', 'TMS', 'TCK', 'ITC']):
        return 'debug'
    if any(kw in name_upper for kw in ['DDR', 'DQ', 'PSDDR']):
        return 'memory'
    return 'other'


def compare(sch_signals, rtl_ports, aliases, ignore_pattern=None):
    """Compare schematic signals against RTL ports."""
    results = {
        'exact_match': [],      # Same name in both
        'alias_match': [],      # Different name, matched via alias
        'sch_only': [],         # In schematic but not in RTL
        'rtl_only': [],         # In RTL but not in schematic
        'ignored': [],          # Matched ignore pattern
    }

    rtl_port_set = set(rtl_ports)
    sch_matched = set()
    rtl_matched = set()

    ignore_re = re.compile(ignore_pattern) if ignore_pattern else None

    for sig in sorted(sch_signals):
        if ignore_re and ignore_re.search(sig):
            results['ignored'].append(sig)
            continue

        # Exact match
        if sig in rtl_port_set:
            results['exact_match'].append({
                'schematic': sig,
                'rtl': sig,
                'category': categorize_signal(sig),
            })
            sch_matched.add(sig)
            rtl_matched.add(sig)
            continue

        # Case-insensitive match
        for rp in rtl_port_set:
            if sig.lower() == rp.lower():
                results['alias_match'].append({
                    'schematic': sig,
                    'rtl': rp,
                    'match_type': 'case_insensitive',
                    'category': categorize_signal(sig),
                })
                sch_matched.add(sig)
                rtl_matched.add(rp)
                break
        else:
            # Alias match
            rtl_name = try_alias_match(sig, rtl_port_set, aliases)
            if rtl_name:
                results['alias_match'].append({
                    'schematic': sig,
                    'rtl': rtl_name,
                    'match_type': 'alias_rule',
                    'category': categorize_signal(sig),
                })
                sch_matched.add(sig)
                rtl_matched.add(rtl_name)
            else:
                results['sch_only'].append({
                    'signal': sig,
                    'category': categorize_signal(sig),
                })

    # Find RTL ports not matched
    for rp in sorted(rtl_port_set):
        if rp not in rtl_matched:
            if ignore_re and ignore_re.search(rp):
                continue
            results['rtl_only'].append({
                'port': rp,
                'category': categorize_signal(rp),
            })

    return results


def generate_report(results, output_file=None, generate_xdc=False):
    """Generate a markdown comparison report."""
    lines = []

    total_sch = (len(results['exact_match']) + len(results['alias_match']) +
                 len(results['sch_only']))
    total_rtl = (len(results['exact_match']) + len(results['alias_match']) +
                 len(results['rtl_only']))
    matched = len(results['exact_match']) + len(results['alias_match'])

    lines.append('# Schematic-to-RTL Signal Comparison Report\n')
    lines.append('## Summary\n')
    lines.append(f'| Metric | Count |')
    lines.append(f'|--------|-------|')
    lines.append(f'| Schematic signals analyzed | {total_sch} |')
    lines.append(f'| RTL ports analyzed | {total_rtl} |')
    lines.append(f'| Exact match | {len(results["exact_match"])} |')
    lines.append(f'| Alias match (naming difference) | {len(results["alias_match"])} |')
    lines.append(f'| **Total matched** | **{matched}** |')
    lines.append(f'| Schematic only (missing in RTL) | {len(results["sch_only"])} |')
    lines.append(f'| RTL only (missing in schematic) | {len(results["rtl_only"])} |')
    lines.append(f'| Ignored | {len(results["ignored"])} |')
    lines.append('')

    if results['exact_match']:
        lines.append('## Exact Matches\n')
        lines.append('| Signal | Category |')
        lines.append('|--------|----------|')
        for m in results['exact_match']:
            lines.append(f"| {m['schematic']} | {m['category']} |")
        lines.append('')

    if results['alias_match']:
        lines.append('## Alias Matches (Naming Convention Differences)\n')
        lines.append('| Schematic Signal | RTL Port | Match Type | Category |')
        lines.append('|-----------------|----------|------------|----------|')
        for m in results['alias_match']:
            lines.append(f"| {m['schematic']} | {m['rtl']} | {m['match_type']} | {m['category']} |")
        lines.append('')

    if results['sch_only']:
        lines.append('## Schematic Only (Not Found in RTL)\n')
        lines.append('These signals exist in the schematic but have no corresponding RTL port.\n')
        lines.append('| Signal | Category | Action Needed |')
        lines.append('|--------|----------|---------------|')
        for s in results['sch_only']:
            action = 'Check if needed in RTL'
            cat = s['category']
            if cat == 'debug':
                action = 'May be PS-side or unused'
            elif cat == 'memory':
                action = 'Handled by PS/MIG IP'
            elif cat == 'clock_reset':
                action = 'Verify clock source'
            lines.append(f"| {s['signal']} | {cat} | {action} |")
        lines.append('')

    if results['rtl_only']:
        lines.append('## RTL Only (Not Found in Schematic)\n')
        lines.append('These RTL ports have no corresponding schematic signal.\n')
        lines.append('| Port | Category | Action Needed |')
        lines.append('|------|----------|---------------|')
        for r in results['rtl_only']:
            lines.append(f"| {r['port']} | {r['category']} | Verify schematic has this signal |")
        lines.append('')

    if generate_xdc and results['alias_match']:
        lines.append('## XDC Constraint File Suggestions\n')
        lines.append('```tcl')
        lines.append('# Auto-generated pin mapping suggestions')
        lines.append('# Verify PACKAGE_PIN values against schematic/PCB')
        for m in results['alias_match']:
            lines.append(f"# set_property PACKAGE_PIN <pin> [get_ports {{{m['rtl']}}}]"
                         f"  ;# Schematic: {m['schematic']}")
        lines.append('```\n')

    report = '\n'.join(lines)

    if output_file:
        with open(output_file, 'w', encoding='utf-8') as f:
            f.write(report)
        print(f"Report written to {output_file}", file=sys.stderr)
    else:
        print(report)

    return results


def main():
    parser = argparse.ArgumentParser(description='Compare schematic signals vs RTL ports')
    parser.add_argument('signals', nargs='?', help='Schematic signals JSON file')
    parser.add_argument('ports', nargs='?', help='RTL ports JSON file')
    parser.add_argument('--sch-dir', help='Altium schematic directory (direct mode)')
    parser.add_argument('--rtl-dir', help='Verilog source directory (direct mode)')
    parser.add_argument('--top', help='Top-level module name')
    parser.add_argument('--output', '-o', help='Output report file')
    parser.add_argument('--alias-file', help='Custom alias rules JSON')
    parser.add_argument('--ignore', help='Regex pattern for signals to ignore')
    parser.add_argument('--strict', action='store_true', help='Fail on mismatch')
    parser.add_argument('--xdc', action='store_true', help='Generate XDC suggestions')
    parser.add_argument('--sch-filter', help='Only include schematic signals with prefix')

    args = parser.parse_args()

    # Load aliases
    aliases = load_aliases(args.alias_file)

    # Direct mode: parse both directories
    if args.sch_dir and args.rtl_dir:
        script_dir = os.path.dirname(os.path.abspath(__file__))

        # Parse schematics
        sys.path.insert(0, script_dir)
        from parse_schdoc import parse_directory as parse_sch_dir
        from parse_verilog_ports import parse_directory as parse_rtl_dir, find_top_module

        sch_results = parse_sch_dir(args.sch_dir)
        all_sch_signals = set()
        for signals in sch_results.values():
            all_sch_signals.update(signals)

        if args.sch_filter:
            all_sch_signals = {s for s in all_sch_signals if s.startswith(args.sch_filter)}

        rtl_modules = parse_rtl_dir(args.rtl_dir)
        top = args.top or find_top_module(rtl_modules)
        if top and top in rtl_modules:
            rtl_port_names = {p['name'] for p in rtl_modules[top]['ports']}
        else:
            rtl_port_names = set()
            for mod in rtl_modules.values():
                rtl_port_names.update(p['name'] for p in mod['ports'])

    elif args.signals and args.ports:
        # JSON mode
        with open(args.signals, 'r') as f:
            sch_data = json.load(f)
        with open(args.ports, 'r') as f:
            rtl_data = json.load(f)

        all_sch_signals = set(sch_data.get('all_signals', []))
        if args.sch_filter:
            all_sch_signals = {s for s in all_sch_signals if s.startswith(args.sch_filter)}

        top = rtl_data.get('top_module')
        if top and top in rtl_data.get('modules', {}):
            rtl_port_names = {p['name'] for p in rtl_data['modules'][top]['ports']}
        else:
            rtl_port_names = set()
            for mod in rtl_data.get('modules', {}).values():
                rtl_port_names.update(p['name'] for p in mod['ports'])
    else:
        parser.error('Provide either (signals.json ports.json) or (--sch-dir --rtl-dir)')
        return

    # Compare
    results = compare(all_sch_signals, rtl_port_names, aliases, args.ignore)
    generate_report(results, args.output, args.xdc)

    if args.strict and (results['sch_only'] or results['rtl_only']):
        sys.exit(1)


if __name__ == '__main__':
    main()
