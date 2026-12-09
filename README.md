# 6-bit CPU in VHDL

An undergraduate Hardware-Software Co-Design project implementing a multicycle 6-bit CPU at the register-transfer level. A finite-state machine handles instruction fetch, decode, and execution. The datapath includes four general-purpose registers, an ALU, a program counter, and a memory interface.

## Instruction set

| Opcode | Instruction | Operation |
| --- | --- | --- |
| 000 | LOAD | Load an immediate value into a register |
| 001 | ADD | Add register values |
| 010 | SUB | Subtract register values |
| 011 | JNZ | Jump if the tested value is nonzero |
| 100 | MUL | Multiply register values |
| 101 | DIV | Divide register values with a zero-divisor check |
| 110 | POW | Exponentiation |

MUL, DIV, and POW extend the base course instruction set.

## Simulation

Compile the [CPU RTL](src/cpu_div_pow.vhd) and then the [testbench](tb/cpu_TB.vhd) in a VHDL simulator. Simulate the testbench entity `cpu_TB_div_pow` and inspect the clock, reset, memory address, and memory data waveforms. The [original simulation script](tb/cpu_TB_runtest.do) uses paths from the original course project. Point its compile steps at the files linked above if you reuse it.

### GHDL smoke test

From the repository root, run these commands with GHDL installed:

```bash
ghdl -a --std=08 src/cpu_div_pow.vhd tb/cpu_TB.vhd
ghdl -e --std=08 cpu_TB_div_pow
ghdl -r --std=08 cpu_TB_div_pow --assert-level=error --stop-time=201us
```

Look for `TB: Simulation finished.` in the output. CI checks for that
marker and fails on simulation errors. The testbench supplies a sample
instruction sequence and reports execution activity for waveform inspection.
The smoke test checks that the simulation completes.

The repository also includes a [Python assembler](assembler/assembler.py) with its own Tiny16 instruction format. Run `python3 assembler/assembler.py --help` to see its options. The VHDL testbench is the entry point for simulating the 6-bit CPU.

[Read the project report in Persian](docs/Report%20%28Persian%29.pdf).

## Reuse

This project is provided for educational purposes. You may reuse or modify the code with proper attribution.
