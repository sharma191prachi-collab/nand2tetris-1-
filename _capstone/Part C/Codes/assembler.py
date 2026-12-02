"""
Hack Assembler (Nand to Tetris) - two-pass
Usage:  python assembler.py <file.asm>

Outputs (same folder as the .asm file):
  <name>.hack : 16-bit binary instructions, one per line
  <name>.lst  : listing file (address | binary | source line)   [K = 53 extra feature]
"""

import os
import re
import sys

# ---------------- Instruction tables ----------------
COMP = {
    # a = 0
    "0": "0101010", "1": "0111111", "-1": "0111010",
    "D": "0001100", "A": "0110000", "!D": "0001101", "!A": "0110001",
    "-D": "0001111", "-A": "0110011", "D+1": "0011111", "A+1": "0110111",
    "D-1": "0001110", "A-1": "0110010", "D+A": "0000010", "A+D": "0000010",
    "D-A": "0010011", "A-D": "0000111", "D&A": "0000000", "A&D": "0000000",
    "D|A": "0010101", "A|D": "0010101",
    # a = 1
    "M": "1110000", "!M": "1110001", "-M": "1110011", "M+1": "1110111",
    "M-1": "1110010", "D+M": "1000010", "M+D": "1000010", "D-M": "1010011",
    "M-D": "1000111", "D&M": "1000000", "M&D": "1000000",
    "D|M": "1010101", "M|D": "1010101",
}

DEST = {
    "": "000", "M": "001", "D": "010", "MD": "011", "DM": "011",
    "A": "100", "AM": "101", "MA": "101", "AD": "110", "DA": "110",
    "AMD": "111", "ADM": "111", "MAD": "111", "MDA": "111",
    "DAM": "111", "DMA": "111",
}

JUMP = {
    "": "000", "JGT": "001", "JEQ": "010", "JGE": "011",
    "JLT": "100", "JNE": "101", "JLE": "110", "JMP": "111",
}

PREDEFINED = {
    "SP": 0, "LCL": 1, "ARG": 2, "THIS": 3, "THAT": 4,
    "SCREEN": 16384, "KBD": 24576,
}
for _i in range(16):
    PREDEFINED["R%d" % _i] = _i

SYMBOL_RE = re.compile(r"^[A-Za-z_.$:][A-Za-z0-9_.$:]*$")


def clean(line):
    """Remove comments and all whitespace."""
    line = line.split("//")[0]
    return "".join(line.split())


# ---------------- Translation helpers ----------------
def translate_c(instr):
    """Translate a C-instruction. Raises ValueError with a message on error."""
    dest, comp, jump = "", instr, ""
    if "=" in instr:
        dest, comp = instr.split("=", 1)
    if ";" in comp:
        comp, jump = comp.split(";", 1)

    if dest not in DEST:
        raise ValueError("unknown destination '%s'" % dest)
    if comp not in COMP:
        raise ValueError("unknown computation '%s'" % comp)
    if jump not in JUMP:
        raise ValueError("unknown jump '%s'" % jump)
    return "111" + COMP[comp] + DEST[dest] + JUMP[jump]


def main():
    if len(sys.argv) != 2:
        print("Usage: python assembler.py <file.asm>")
        sys.exit(1)

    path = sys.argv[1]
    if not path.lower().endswith(".asm"):
        print("Error: input must be a .asm file")
        sys.exit(1)
    if not os.path.isfile(path):
        print("Error: file not found: %s" % path)
        sys.exit(1)

    with open(path, "r") as f:
        raw_lines = f.read().splitlines()

    symbols = dict(PREDEFINED)
    label_names = []        # labels, in order of definition
    variable_names = []     # variables, in order of allocation
    errors = []

    # ---------------- FIRST PASS ----------------
    # Remove comments/blank lines, record labels (LOOP), (END) in symbol table.
    program = []            # list of (line_no, source_text, cleaned_instruction)
    rom_address = 0
    for line_no, raw in enumerate(raw_lines, start=1):
        code = clean(raw)
        if not code:
            continue
        if code.startswith("("):
            if not code.endswith(")") or len(code) < 3:
                errors.append("Line %d: invalid label '%s'" % (line_no, code))
                continue
            name = code[1:-1]
            if not SYMBOL_RE.match(name):
                errors.append("Line %d: invalid label name '%s'" % (line_no, name))
            elif name in symbols:
                errors.append("Line %d: label '%s' already defined" % (line_no, name))
            else:
                symbols[name] = rom_address
                label_names.append(name)
            continue
        program.append((line_no, raw.strip(), code))
        rom_address += 1

    # ---------------- SECOND PASS ----------------
    # A-instruction -> 0 + 15-bit address (new variables from RAM 16)
    # C-instruction -> 111 + comp + dest + jump
    next_var = 16
    output = []             # list of (address, binary, source_text)
    for address, (line_no, source, code) in enumerate(program):
        if code.startswith("@"):
            value = code[1:]
            if value == "":
                errors.append("Line %d: invalid instruction '%s' - missing address" % (line_no, code))
                continue
            if value.isdigit():
                num = int(value)
                if num > 32767:
                    errors.append("Line %d: invalid instruction '%s' - address out of range (max 32767)" % (line_no, code))
                    continue
            elif SYMBOL_RE.match(value):
                if value not in symbols:
                    symbols[value] = next_var
                    variable_names.append(value)
                    next_var += 1
                num = symbols[value]
            else:
                errors.append("Line %d: invalid instruction '%s' - bad symbol '%s'" % (line_no, code, value))
                continue
            binary = format(num, "016b")
        else:
            try:
                binary = translate_c(code)
            except ValueError as e:
                errors.append("Line %d: invalid instruction '%s' - %s" % (line_no, code, e))
                continue
        output.append((address, binary, source))

    # ---------------- Errors: stop, no output ----------------
    if errors:
        for e in errors:
            print(e)
        print("Assembly failed: %d error(s). No .hack file written." % len(errors))
        sys.exit(1)

    # ---------------- Write .hack ----------------
    base = os.path.splitext(path)[0]
    hack_path = base + ".hack"
    lst_path = base + ".lst"

    with open(hack_path, "w") as f:
        for _, binary, _ in output:
            f.write(binary + "\n")

    print("OK: %d instructions written to %s" % (len(output), hack_path))

    # ---------------- Symbol table ----------------
    print("SYMBOL TABLE")
    print("%-16s%-10s%s" % ("Symbol", "Address", "Type"))
    for name in label_names:
        print("%-16s%-10d%s" % (name, symbols[name], "label (ROM)"))
    for name in variable_names:
        print("%-16s%-10d%s" % (name, symbols[name], "variable (RAM)"))

    # ---------------- Write .lst (extra feature, K mod 3 = 2) ----------------
    with open(lst_path, "w") as f:
        f.write("%-8s %-18s %s\n" % ("ADDR", "BINARY", "SOURCE"))
        f.write("-" * 50 + "\n")
        for address, binary, source in output:
            f.write("%-8d %-18s %s\n" % (address, binary, source))
    print()
    print("Listing written to %s" % lst_path)


if __name__ == "__main__":
    main()
