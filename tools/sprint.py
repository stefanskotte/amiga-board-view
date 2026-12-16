"""Read Sprint-Layout 6 board files (.lay6).

A Python port of the reading half of KiCad's sprint_layout_parser.cpp (GPL-3.0-or-later; pcbnew/pcb_io/sprint_layout at
commit 56535244d71ed1dddb33a67337bdd61e3c05a169), version 6 only. Coordinates are in 1/10000 mm with y up, as in the file;
`mm()` converts. Nothing here interprets the board: it returns what the file says.
"""
import math, struct
from dataclasses import dataclass, field

class SprintError(Exception): pass

THT_PAD, POLY, CIRCLE, LINE, TEXT, SMD_PAD = 2, 4, 5, 6, 7, 8
TYPES = {1, 2, 3, 4, 5, 6, 7, 8}   # 1 segment and 3 outline text exist only in older versions
# Layers: 1 top copper, 2 top silk, 3 bottom copper, 4 bottom silk, 5 inner 1, 6 inner 2, 7 outline.
C1, S1, C2, S2, I1, I2, OUTLINE = 1, 2, 3, 4, 5, 6, 7

def mm(v): return v / 10000.0

@dataclass
class Obj:
    type: int; x: float; y: float; outer: float; inner: float; line_width: int; layer: int; shape: int
    component_id: int = 0; start_angle: int = 0; filled: int = 0; clearance: int = 0
    thermal: int = 0   # KiCad's mirror_h: for pads, thermal-relief spokes to the ground plane
    mirror_v: int = 0; keepout: int = 0; rotation: int = 0; plated: int = 0; soldermask: int = 0
    text: str = ''; identifier: str = ''
    groups: list = field(default_factory=list); points: list = field(default_factory=list)
    children: list = field(default_factory=list); component: dict | None = None

@dataclass
class Board:
    name: str; size: tuple; ground_plane: list; multilayer: int; center: tuple
    objects: list; connections: list

@dataclass
class File:
    version: int; boards: list; project: dict

class _R:
    def __init__(self, b): self.b, self.p = b, 0
    def take(self, n):
        if self.p + n > len(self.b): raise SprintError(f'the file ends early (at byte {self.p}, {n} more needed)')
        v = self.b[self.p:self.p + n]; self.p += n; return v
    def un(self, f): return struct.unpack('<' + f, self.take(struct.calcsize('<' + f)))[0]
    def u8(self): return self.un('B')
    def u16(self): return self.un('H')
    def u32(self): return self.un('I')
    def i32(self): return self.un('i')
    def f32(self): return self.un('f')
    def f64(self): return self.un('d')
    def fixed(self, n): k = self.u8(); return self.take(n)[:min(k, n)].decode('cp1251')
    def var(self):
        n = self.u32()
        if n > 100000: raise SprintError(f'a text of {n} bytes at byte {self.p}: not a Sprint-Layout 6 file, or a damaged one')
        return self.take(n).decode('cp1251')

def _points(r):
    n, out = r.u32(), []
    for _ in range(n):
        x, y = r.f32(), r.f32()
        if x != 0.0 and not (math.isfinite(x) and abs(x) >= 1.1754944e-38):   # KiCad: a point that isn't a normal float ends the list
            r.p -= 8; break
        out.append((x, y))
    return out

def _obj(r, child=False):
    t = r.u8()
    if t not in TYPES: raise SprintError(f'unknown object type {t} at byte {r.p - 1}')
    o = Obj(t, r.f32(), r.f32(), r.f32(), r.f32(), r.i32(), 0, 0)
    r.take(1); o.layer = r.u8(); o.shape = r.u8()
    r.take(4); o.component_id = r.u16(); r.take(1); o.start_angle = r.i32(); r.take(5); o.filled = r.u8(); o.clearance = r.i32()
    r.take(5); o.thermal = r.u8(); o.mirror_v = r.u8(); o.keepout = r.u8(); o.rotation = r.i32(); o.plated = r.u8(); o.soldermask = r.u8(); r.take(18)
    if not child:
        o.text = r.var(); o.identifier = r.var()
        o.groups = [r.u32() for _ in range(r.u32())]
    if t in (THT_PAD, POLY, LINE, SMD_PAD): o.points = _points(r)
    elif t == TEXT:
        n = r.u32()
        if n > 10000: raise SprintError(f'a text with {n} strokes at byte {r.p}: a damaged file')
        o.children = [_obj(r, True) for _ in range(n)]
        if o.shape == 1:   # this text is a component's reference and carries the component's data
            o.component = dict(off_x=r.f32(), off_y=r.f32(), center_mode=r.u8(), rotation=r.f64(), package=r.var(), comment=r.var(), use=r.u8())
    return o

def read(path):
    with open(path, 'rb') as f: data = f.read()
    if len(data) < 8 or data[1:4] != b'\x33\xaa\xff': raise SprintError(f'{path} is not a Sprint-Layout file')
    if data[0] != 6: raise SprintError(f'{path} is Sprint-Layout file version {data[0]}; only version 6 (.lay6) is read')
    r = _R(data); r.p = 4
    boards = []
    n = r.u32()
    if not 1 <= n <= 100: raise SprintError(f'{path}: {n} boards in one file')
    for _ in range(n):
        name = r.fixed(30); r.take(4); size = (mm(r.u32()), mm(r.u32())); gp = [r.u8() for _ in range(7)]
        r.f64(); r.f64(); r.u32(); r.u32(); r.take(4); r.take(9); r.fixed(200); r.fixed(200); r.take(32)
        center = (r.i32(), r.i32()); multi = r.u8()
        k = r.u32()
        if k > 10_000_000: raise SprintError(f'{path}: {k} objects in one board')
        objs = [_obj(r) for _ in range(k)]
        conns = [[r.u32() for _ in range(r.u32())] for o in objs if o.type in (THT_PAD, SMD_PAD)]
        boards.append(Board(name, size, gp, multi, center, objs, conns))
    r.u32()
    project = dict(name=r.fixed(100), author=r.fixed(100), company=r.fixed(100), comment=r.var())
    if r.p != len(data): raise SprintError(f'{path}: {len(data) - r.p} bytes after the end of the board data; not read safely')
    return File(6, boards, project)
