# Altium SchDoc Signal Extraction Reference

## File Format

Altium Designer .SchDoc files are **OLE2 compound documents** (same container as .doc/.xls).
The primary data stream is `FileHeader`, which contains all schematic objects as
key=value pairs encoded in UTF-8.

## Extraction Method

```python
import olefile, re

ole = olefile.OleFileIO('file.SchDoc')
for stream in ole.listdir():
    data = ole.openstream('/'.join(stream)).read()
    text = data.decode('utf-8', errors='ignore')
    nets = re.findall(r'(?:Name|NetName|Text|Designator)=([A-Za-z0-9_\[\]#]+)', text)
```

### Key Fields

| Field | Contains |
|-------|----------|
| `Name=` | Port names, pin names, bus names |
| `NetName=` | Net labels on wires |
| `Text=` | Free text annotations, net labels |
| `Designator=` | Component reference designators (R1, U2, etc.) |

## Filtering Noise

Altium stores many metadata fields that are NOT signal names:
- Document properties: Author, Title, Date, ProjectName, etc.
- Random UIDs: 8+ character uppercase strings (e.g., AFRYUYWG)
- Component metadata: ComponentKind, Manufacturer, Datasheet, etc.

### Random UID Detection Heuristic

Altium generates random 8-character uppercase identifiers. These can be filtered by:
1. Length >= 8 characters
2. All uppercase letters
3. Not matching any known signal keyword (SOC, ADC, SPI, etc.)

## Signal Naming Conventions by Manufacturer

### Altium/Hardware Convention
- Active low: suffix `#` (e.g., `CS0#`, `RST_SEC#`)
- SOC module prefix: `SOC0_`, `SOC1_`, `SOC2_`
- FPGA-side signals: `_F` suffix (e.g., `S0_AD0SPI_SCLK_F`)
- Isolation boundary: `S0_iso*` (pre-isolator), `S0_*_F` (post-isolator, FPGA side)
- Failsafe circuit: `CON_F_` prefix (FPGA output before failsafe circuit)

### Verilog/RTL Convention
- Active low: suffix `_N` or `_n` (e.g., `CS_N`, `rst_n`)
- No SOC prefix (single FPGA program)
- Functional naming: `CON_`, `ACQ_`, `ADSPI_`, `LSX_ACQ_`

## Triple Modular Redundancy (TMR) Patterns

In TMR designs, signals repeat with SOC index:
- `SOC0_CON_ZD`, `SOC1_CON_ZD`, `SOC2_CON_ZD`

The RTL program is identical for all three FPGAs, so only one set of
signal names exists in Verilog. When comparing, match against `SOC0_*`
(or any one index) and ignore the others.

## Schematic Hierarchy

Typical Altium project hierarchy for FPGA boards:

```
PD_TOP.SchDoc           ← Board top level
├── MSOC0_TOP.SchDoc    ← FPGA module 0 top
│   ├── MSOC0_Page0     ← Power supplies
│   ├── MSOC0_Page1     ← PL I/O (control, acquisition, SPI)
│   ├── MSOC0_Page2     ← PS (DDR, boot)
│   └── MSOC0_Page3     ← PS (QSPI, UART, misc)
├── MSOC1_TOP.SchDoc    ← FPGA module 1 (identical)
├── MSOC2_TOP.SchDoc    ← FPGA module 2 (identical)
├── CON_IN.SchDoc       ← Input connector
├── CON_OUT.SchDoc      ← Output connector
├── IAD_A/B/C.SchDoc    ← ADC circuits (one per FPGA)
├── B1PD.SchDoc         ← Power distribution stage 1
├── B2_B6.SchDoc        ← Power distribution stages 2-6
├── POW_SW_1.SchDoc     ← Power switching
└── SOC_Debug.SchDoc    ← JTAG/debug interface
```

For signal comparison, focus on **Page1** (PL I/O) as it contains the
FPGA programmable logic signals.

## Growth Notes

When encountering new naming conventions, add them to:
1. `DEFAULT_ALIASES` in `compare_signals.py`
2. `SIGNAL_CATEGORIES` in `parse_schdoc.py`
3. This reference document
