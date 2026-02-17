#!/usr/bin/env python3
from __future__ import annotations
import re
from dataclasses import dataclass, field
from typing import List, Dict, Tuple, Optional, Callable, Union
from pathlib import Path

def to_int(val: int, bits: int, signed: bool=False) -> int:
    if signed:
        minv = -(1<<(bits-1))
        maxv = (1<<(bits-1))-1
    else:
        minv = 0
        maxv = (1<<bits)-1
    if val < minv or val > maxv:
        raise ValueError(f"Immediate {val} out of range for {bits}-bit {'signed' if signed else 'unsigned'} field [{minv}, {maxv}]")
    return val & ((1<<bits)-1)

TOKEN_RE = re.compile(r"""
    (?P<ws>\s+)
  | (?P<comment>;[^\n]*)
  | (?P<num>0x[0-9A-Fa-f]+|\d+)
  | (?P<ident>[A-Za-z_][A-Za-z0-9_]*)
  | (?P<lbrack>\[)
  | (?P<rbrack>\])
  | (?P<colon>:)
  | (?P<comma>,)
  | (?P<lparen>\()
  | (?P<rparen>\))
  | (?P<op>(<<|>>|\+|-|\*|/|&|\||\^))
  | (?P<string>"[^"]*")
""", re.VERBOSE)

@dataclass
class Tok:
    kind: str
    value: str
    pos: int

def tokenize(line:str)->List[Tok]:
    toks: List[Tok] = []
    i = 0
    while i < len(line):
        m = TOKEN_RE.match(line, i)
        if not m:
            raise SyntaxError(f"Bad token near: {line[i: i+20]}")
        kind = m.lastgroup
        s = m.group(kind)
        i = m.end()
        if kind in ('ws', 'comment'):
            continue
        toks.append(Tok(kind, s, m.start()))
    return toks

PRECEDENCE = {'|':1,'^':2,'&':3,'<<':4,'>>':4,'+':5,'-':5,'*':6,'/':6}

class ExprParser:
    def __init__(self, toks: List[Tok]):
        self.toks = toks
        self.i = 0
    def peek(self)->Optional[Tok]:
        return self.toks[self.i] if self.i < len(self.toks) else None
    def take(self)->Optional[Tok]:
        t = self.peek()
        if t: self.i += 1
        return t
    def parse(self):
        return self.parse_expr(0)
    def parse_expr(self, min_bp:int):
        t = self.take()
        if not t: raise SyntaxError("Unexpected end of expression")
        if t.kind == 'num':
            if t.value.startswith('0x'): left = ('imm', int(t.value,16))
            else: left = ('imm', int(t.value,10))
        elif t.kind == 'ident':
            left = ('sym', t.value)
        elif t.kind == 'op' and t.value in ('+','-'):
            rhs = self.parse_expr(PRECEDENCE['*'])
            left = ('un', t.value, rhs)
        elif t.kind == 'lparen':
            left = self.parse_expr(0)
            if not (self.peek() and self.peek().kind=='rparen'):
                raise SyntaxError("Missing )")
            self.take()
        else:
            raise SyntaxError(f"Bad token in expression: {t.kind} {t.value}")
        while True:
            t = self.peek()
            if not t or t.kind!='op':
                break
            op = t.value
            bp = PRECEDENCE.get(op, -1)
            if bp < min_bp: break
            self.take()
            rhs = self.parse_expr(bp+1)
            left = ('bin', op, left, rhs)
        return left

def eval_expr(ast, syms:Dict[str,int]):
    kind = ast[0]
    if kind == 'imm':
        return ast[1]
    if kind == 'sym':
        name = ast[1]
        if name not in syms: raise KeyError(f"Undefined symbol: {name}")
        return syms[name]
    if kind == 'un':
        op, rhs = ast[1], ast[2]
        v = eval_expr(rhs, syms)
        return +v if op=='+' else -v
    if kind == 'bin':
        op, a1, a2 = ast[1], ast[2], ast[3]
        x, y = eval_expr(a1, syms), eval_expr(a2, syms)
        if op=='+': return x+y
        if op=='-': return x-y
        if op=='*': return x*y
        if op=='/': return x//y
        if op=='&': return x & y
        if op=='|': return x | y
        if op=='^': return x ^ y
        if op=='<<': return x << y
        if op=='>>': return x >> y
    raise ValueError(f"Bad expr node: {ast}")

REGS = {f'R{i}': i for i in range(8)}
def parse_reg(tok:str)->int:
    t = tok.upper()
    if t not in REGS:
        raise ValueError(f"Unknown register '{tok}', expected R0..R7")
    return REGS[t]

def pack_rrr(op:int, rd:int, rs:int, rt:int)->int:
    return ((op & 0xF)<<12) | ((rd & 0x7)<<9) | ((rs & 0x7)<<6) | ((rt & 0x7)<<3)

def pack_ri(op:int, rd:int, rs:int, imm6:int)->int:
    return ((op & 0xF)<<12) | ((rd & 0x7)<<9) | ((rs & 0x7)<<6) | (imm6 & 0x3F)

def pack_mem(op:int, rd:int, rs:int, off6:int)->int:
    return pack_ri(op, rd, rs, off6)

def pack_ldi(op:int, rd:int, imm9:int)->int:
    return ((op & 0xF)<<12) | ((rd & 0x7)<<9) | (imm9 & 0x1FF)

def pack_jmp(op:int, rel12:int)->int:
    return ((op & 0xF)<<12) | (rel12 & 0xFFF)

def pack_branch(op:int, rs:int, rt:int, rel6:int)->int:
    return ((op & 0xF)<<12) | ((rs & 0x7)<<9) | ((rt & 0x7)<<6) | (rel6 & 0x3F)

def pack_shift(op:int, rd:int, rs:int, shamt3:int)->int:
    return ((op & 0xF)<<12) | ((rd & 0x7)<<9) | ((rs & 0x7)<<6) | ((shamt3 & 0x7)<<3)

class Encoders:
    @staticmethod
    def NOP(args, ctx): return ((0x0<<12))
    @staticmethod
    def HALT(args, ctx): return ((0xF<<12))
    @staticmethod
    def RRR(opc):
        def enc(args, ctx):
            rd, rs, rt = args
            return pack_rrr(opc, parse_reg(rd), parse_reg(rs), parse_reg(rt))
        return enc
    @staticmethod
    def ADDI(args, ctx):
        rd, rs, imm = args
        v = ctx.eval(imm)
        v = to_int(v, 6, signed=True)
        return pack_ri(0x6, parse_reg(rd), parse_reg(rs), v)
    @staticmethod
    def LD(args, ctx):
        rd, mem = args
        m = re.match(r'^\[(.+)\]$', mem.replace(' ',''))
        if not m: raise ValueError("Expected memory operand like [R1+4]")
        inside = m.group(1)
        if '+' in inside:
            b, off = inside.split('+',1)
        else:
            b, off = inside, '0'
        rs = parse_reg(b)
        v = ctx.eval(off)
        v = to_int(v, 6, signed=True)
        return pack_mem(0x7, parse_reg(rd), rs, v)
    @staticmethod
    def ST(args, ctx):
        rd, mem = args
        m = re.match(r'^\[(.+)\]$', mem.replace(' ',''))
        if not m: raise ValueError("Expected memory operand like [R1+4]")
        inside = m.group(1)
        if '+' in inside:
            b, off = inside.split('+',1)
        else:
            b, off = inside, '0'
        rs = parse_reg(b)
        v = ctx.eval(off)
        v = to_int(v, 6, signed=True)
        return pack_mem(0x8, parse_reg(rd), rs, v)
    @staticmethod
    def LDI(args, ctx):
        rd, imm = args
        v = ctx.eval(imm)
        v = to_int(v, 9, signed=False)
        return pack_ldi(0x9, parse_reg(rd), v)
    @staticmethod
    def JMP(args, ctx):
        (target,) = args
        rel = ctx.rel_to(target, bits=12, signed=True)
        return pack_jmp(0xA, rel)
    @staticmethod
    def BEQ(args, ctx):
        rs, rt, target = args
        rel = ctx.rel_to(target, bits=6, signed=True)
        return pack_branch(0xB, parse_reg(rs), parse_reg(rt), rel)
    @staticmethod
    def BNE(args, ctx):
        rs, rt, target = args
        rel = ctx.rel_to(target, bits=6, signed=True)
        return pack_branch(0xC, parse_reg(rs), parse_reg(rt), rel)
    @staticmethod
    def SHL(args, ctx):
        rd, rs, sh = args
        v = ctx.eval(sh)
        v = to_int(v, 3, signed=False)
        return pack_shift(0xD, parse_reg(rd), parse_reg(rs), v)
    @staticmethod
    def SHR(args, ctx):
        rd, rs, sh = args
        v = ctx.eval(sh)
        v = to_int(v, 3, signed=False)
        return pack_shift(0xE, parse_reg(rd), parse_reg(rs), v)

INSTR_SET: Dict[str, Callable] = {
    'NOP': Encoders.NOP,
    'HALT': Encoders.HALT,
    'ADD': Encoders.RRR(0x1),
    'SUB': Encoders.RRR(0x2),
    'AND': Encoders.RRR(0x3),
    'OR':  Encoders.RRR(0x4),
    'XOR': Encoders.RRR(0x5),
    'ADDI': Encoders.ADDI,
    'LD': Encoders.LD,
    'ST': Encoders.ST,
    'LDI': Encoders.LDI,
    'JMP': Encoders.JMP,
    'BEQ': Encoders.BEQ,
    'BNE': Encoders.BNE,
    'SHL': Encoders.SHL,
    'SHR': Encoders.SHR,
}

@dataclass
class Line:
    num: int
    text: str
    label: Optional[str] = None
    mnemonic: Optional[str] = None
    args: List[str] = field(default_factory=list)
    is_dir: bool = False

class Context:
    def __init__(self, syms:Dict[str,int], loc:int, loc_by_line:Dict[int,int]):
        self.syms = syms
        self.loc = loc
        self.loc_by_line = loc_by_line
    def eval(self, token: str)->int:
        toks = tokenize(token)
        ast = ExprParser([t for t in toks if t.kind not in ('comma',)]).parse()
        return eval_expr(ast, self.syms)
    def rel_to(self, target:str, bits:int, signed:bool=True)->int:
        if target in self.syms:
            addr = self.syms[target]
        else:
            addr = self.eval(target)
        next_pc = self.loc + 2
        rel_bytes = addr - next_pc
        rel_words = rel_bytes // 2
        return to_int(rel_words, bits, signed=signed)

class Assembler:
    def __init__(self):
        self.symbols: Dict[str,int] = {}
        self.equ: Dict[str,int] = {}
        self.location: int = 0
        self.output: bytearray = bytearray()
        self.lines: List[Line] = []
        self.loc_by_line: Dict[int,int] = {}
        self.macros: Dict[str, Tuple[List[str], List[str]]] = {}
        self.listing: List[Tuple[int, str, Optional[int]]] = []
        self.end_assembly = False
    def define_macro(self, name:str, params:List[str], body:List[str]):
        self.macros[name.upper()] = (params, body)
    def expand_macros(self, lines:List[str])->List[str]:
        out: List[str] = []
        i = 0
        while i < len(lines):
            raw = lines[i]
            line = raw.split(';',1)[0].rstrip('\n')
            m = re.match(r'\s*%macro\s+([A-Za-z_]\w*)\s*\((.*?)\)\s*$', line, re.I)
            if m:
                name = m.group(1)
                params = [p.strip() for p in m.group(2).split(',')] if m.group(2).strip() else []
                body: List[str] = []
                i += 1
                while i < len(lines):
                    rawb = lines[i]
                    lineb = rawb.split(';',1)[0].rstrip('\n')
                    if re.match(r'\s*%endmacro\s*$', lineb, re.I):
                        break
                    body.append(lineb)
                    i += 1
                if i == len(lines):
                    raise SyntaxError("Unterminated %macro")
                self.define_macro(name, params, body)
                i += 1
                continue
            m2 = re.match(r'\s*([A-Za-z_]\w*)\s*(\((.*?)\))?\s*$', line)
            if m2:
                call = m2.group(1).upper()
                if call in self.macros:
                    args = [a.strip() for a in (m2.group(3) or '').split(',')] if (m2.group(2)) else []
                    formal, body = self.macros[call]
                    if len(args) != len(formal):
                        raise SyntaxError(f"Macro {call} expects {len(formal)} args, got {len(args)}")
                    subs = {formal[i]: args[i] for i in range(len(formal))}
                    for b in body:
                        bb = b
                        for k,v in subs.items():
                            bb = re.sub(rf'\b{k}\b', v, bb)
                        out.append(bb)
                    i += 1
                    continue
            out.append(line if line.strip() else raw)
            i += 1
        return out
    def parse(self, source:str):
        raw_lines = source.splitlines()
        expanded = self.expand_macros(raw_lines)
        self.lines = []
        for idx, raw in enumerate(expanded, start=1):
            line = raw.split(';',1)[0].rstrip()
            if not line.strip():
                continue
            label = None
            if ':' in line:
                left, right = line.split(':',1)
                if re.match(r'^\s*[A-Za-z_]\w*\s*$', left):
                    label = left.strip()
                    line = right.strip()
            if not line:
                self.lines.append(Line(idx, raw, label=label))
                continue
            m = re.match(r'^\s*\.([A-Za-z_]\w*)\b(.*)$', line)
            if m:
                dirn = m.group(1).lower()
                args_str = m.group(2).strip()
                args = [a.strip() for a in args_str.split(',')] if args_str else []
                self.lines.append(Line(idx, raw, label=label, mnemonic='.'+dirn, args=args, is_dir=True))
            else:
                m2 = re.match(r'^\s*([A-Za-z_]\w*)\b(.*)$', line)
                if not m2:
                    raise SyntaxError(f"Cannot parse line {idx}: {raw}")
                mn = m2.group(1).upper()
                args_str = m2.group(2).strip()
                args = [a.strip() for a in args_str.split(',')] if args_str else []
                self.lines.append(Line(idx, raw, label=label, mnemonic=mn, args=args, is_dir=False))
    def pass1(self):
        self.location = 0
        self.symbols = {**self.equ}
        self.loc_by_line = {}
        for ln in self.lines:
            if ln.label:
                if ln.label in self.symbols:
                    raise SyntaxError(f"Duplicate label {ln.label} on line {ln.num}")
                self.symbols[ln.label] = self.location
            self.loc_by_line[ln.num] = self.location
            if ln.is_dir:
                d = ln.mnemonic.lower()
                if d=='.org':
                    if len(ln.args)!=1: raise SyntaxError(f".org expects 1 arg (line {ln.num})")
                    val = self.eval_expr(ln.args[0])
                    self.location = val
                elif d in ('.word', '.byte'):
                    for a in ln.args:
                        if d=='.word': self.location += 2
                        else: self.location += 1
                elif d=='.align':
                    n = self.eval_expr(ln.args[0])
                    if n<=0: raise SyntaxError(".align arg must be >0")
                    while self.location % n != 0: self.location += 1
                elif d=='.equ':
                    if len(ln.args)!=2: raise SyntaxError(".equ name, expr")
                    name = ln.args[0]
                    val = self.eval_expr(ln.args[1])
                    if name in self.symbols: raise SyntaxError(f".equ duplicate {name}")
                    self.symbols[name] = val
                    self.equ[name] = val
                elif d=='.end':
                    break
                else:
                    raise SyntaxError(f"Unknown directive {d} (line {ln.num})")
            else:
                self.location += 2
    def pass2(self):
        self.output = bytearray()
        self.location = 0
        self.listing = []
        for ln in self.lines:
            self.loc_by_line[ln.num] = self.location
            if ln.is_dir:
                d = ln.mnemonic.lower()
                if d=='.org':
                    self.location = self.eval_expr(ln.args[0])
                    self.ensure_size(self.location)
                elif d=='.word':
                    for a in ln.args:
                        v = self.eval_expr(a)
                        self.emit_word(v)
                elif d=='.byte':
                    for a in ln.args:
                        v = self.eval_expr(a)
                        self.emit_byte(v)
                elif d=='.align':
                    n = self.eval_expr(ln.args[0])
                    while self.location % n != 0:
                        self.emit_byte(0)
                elif d=='.equ':
                    pass
                elif d=='.end':
                    break
                else:
                    raise SyntaxError(f"Unknown directive {d} (line {ln.num})")
                self.listing.append((self.location, ln.text, None))
            else:
                if not ln.mnemonic:
                    self.listing.append((self.location, ln.text, None))
                    continue
                mnem = ln.mnemonic.upper()
                if mnem not in INSTR_SET:
                    raise SyntaxError(f"Unknown instruction '{mnem}' on line {ln.num}")
                ctx = Context(self.symbols, self.location, self.loc_by_line)
                word = INSTR_SET[mnem](ln.args, ctx)
                self.emit_word(word)
                self.listing.append((self.location-2, ln.text, word))
    def ensure_size(self, size:int):
        if len(self.output) < size:
            self.output.extend(b'\x00'*(size - len(self.output)))
    def emit_byte(self, v:int):
        v = to_int(v, 8, signed=False)
        self.ensure_size(self.location)
        if len(self.output)==self.location:
            self.output.append(v)
        else:
            self.output[self.location] = v
        self.location += 1
    def emit_word(self, v:int):
        v = to_int(v, 16, signed=False)
        b0 = v & 0xFF
        b1 = (v>>8) & 0xFF
        self.emit_byte(b0)
        self.emit_byte(b1)
    def eval_expr(self, s:str)->int:
        toks = tokenize(s)
        parser = ExprParser([t for t in toks if t.kind not in ('comma',)])
        ast = parser.parse()
        return eval_expr(ast, self.symbols)
    def assemble(self, source:str)->Tuple[bytearray, Dict[str,int], List[Tuple[int,str,Optional[int]]]]:
        self.parse(source)
        self.pass1()
        self.pass2()
        return self.output, self.symbols, self.listing
    def write_bin(self, path:Union[str, Path]):
        Path(path).write_bytes(self.output)
    def write_hex(self, path:Union[str, Path]):
        data = self.output
        addr = 0
        with open(path, 'w') as f:
            while addr < len(data):
                chunk = data[addr: addr+16]
                reclen = len(chunk)
                recaddr = addr & 0xFFFF
                rectype = 0
                rec = [reclen, (recaddr>>8)&0xFF, recaddr&0xFF, rectype, *chunk]
                csum = ((~(sum(rec) & 0xFF) + 1) & 0xFF)
                f.write(':' + ''.join(f'{b:02X}' for b in rec) + f'{csum:02X}' + '\n')
                addr += reclen
            f.write(':00000001FF\n')

EXAMPLE = r"""
; Demo program for the 16-bit ISA
%macro CLEAR(r)
    XOR r, r, r
%endmacro

.org 0x0000
start:
    CLEAR(R0)
    LDI R2, 8
loop:
    LD  R3, [R1+0]
    BEQ R3, R0, done
    ADD R0, R0, R3
    ADDI R1, R1, 2
    ADDI R2, R2, -1
    BNE R2, R0, loop
done:
    HALT
.align 2
array:
    .word 1, 2, 3, 4, 0, 6, 7, 8
.end
"""

def main():
    import argparse, sys
    ap = argparse.ArgumentParser(description="Tiny16 Assembler")
    ap.add_argument("input", nargs="?", help="assembly source file (.asm)")
    ap.add_argument("-o","--out", help="output binary file (.bin)", default=None)
    ap.add_argument("--hex", help="also write Intel HEX to this path", default=None)
    ap.add_argument("--list", help="write listing file (.lst)", default=None)
    ap.add_argument("--example", action="store_true", help="emit example program to stdout")
    args = ap.parse_args()
    if args.example:
        print(EXAMPLE.strip())
        return 0
    if not args.input:
        print("No input provided. Use --example to see a sample program.", file=sys.stderr)
        return 2
    src = Path(args.input).read_text()
    asm = Assembler()
    binary, symbols, listing = asm.assemble(src)
    if args.out:
        Path(args.out).write_bytes(binary)
    else:
        Path(str(Path(args.input).with_suffix('.bin'))).write_bytes(binary)
    if args.hex:
        asm.write_hex(args.hex)
    if args.list:
        lines = []
        for addr, text, word in listing:
            if word is not None:
                lines.append(f"{addr:04X}: {word:04X}    {text.strip()}")
            else:
                lines.append(f"{addr:04X}:          {text.strip()}")
        Path(args.list).write_text('\n'.join(lines))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
