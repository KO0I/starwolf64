"""Link the browser crew's display lists, animated rigs and cockpit heads for the cartridge."""
from hashlib import sha256
from pathlib import Path
import struct
from xml.etree import ElementTree

from build_wolfen import COCKPIT_HEAD_PATCHES, crc64
from comptool import calculate_crcs
from rom_roster import DEFAULT, PILOTS
from rom_roster_dialogue import TEXT_ROM, TEXT_RAM

ROOT = Path(__file__).resolve().parents[1]
# Above the Original and Reverse campaign modules. Four independent DMA destinations.
MODEL_RAM = 0x007B0000
STRIDE = 0x14000
SELECTION = 0x2000000 - 32
HOOK = 0x598E8
LOADER = 0x2EE00


class Model:
    def __init__(self, resources, names, slot):
        self.resources = resources
        self.names = names
        self.base = MODEL_RAM + slot * STRIDE
        self.data = bytearray(16)  # run, idle, skeleton, head
        self.addresses = {}

    def put(self, data):
        self.data.extend(bytes(-len(self.data) % 8))
        address = self.base + len(self.data)
        self.data.extend(data)
        return address

    def pointer(self, key):
        return self.resource(self.names[key]) if key else 0

    def resource(self, name):
        if name in self.addresses:
            return self.addresses[name]
        data = self.resources[name]
        kind = data[4:8]
        if kind == b'XETO':
            raw = data[80:]
        elif kind == b'XTVO':
            raw = b''.join(struct.pack('>hhhHhh4B', *v) for v in struct.iter_unpack('<hhhHhh4B', data[68:]))
        elif kind == b'BMIL':
            dl, x, y, z, rx, ry, rz, sibling, child = struct.unpack_from('<Q3f3hQQ', data, 64)
            raw = struct.pack('>I3f3h2xII', self.pointer(dl), x, y, z, rx, ry, rz,
                              self.pointer(sibling), self.pointer(child))
        elif kind == b'LEKS':
            raw = b''.join(struct.pack('>I', self.pointer(key)) for key, in struct.iter_unpack('<Q', data[68:])) + bytes(4)
        elif kind == b'MINA':
            frames, limbs, joints = struct.unpack_from('<HHI', data, 64)
            end = 72 + joints * 12
            def shorts(values):
                return self.put(b''.join(struct.pack('>H', v) for v, in struct.iter_unpack('<H', values)))
            raw = struct.pack('>HHII', frames, limbs, shorts(data[end+4:]), shorts(data[72:end]))
        elif kind == b'XTMO':
            fixed = [round(v * 65536) for v in struct.unpack_from('<16f', data, 64)]
            raw = struct.pack('>32H', *(v >> 16 & 65535 for v in fixed), *(v & 65535 for v in fixed))
        elif data.startswith(b'<DisplayList'):
            matrix = ElementTree.fromstring(data).find('Matrix')
            if matrix is None or matrix.get('Param') != 'G_MTX_PUSH':
                raise ValueError('Unknown roster matrix wrapper ' + name)
            raw = struct.pack('>4I', 0x01040040, self.resource(matrix.attrib['Path']), 0xB8000000, 0)
        elif kind == b'TLDO':
            raw = bytearray()
            commands = iter(struct.iter_unpack('<II', data[88:]))  # skip native resource marker
            for command, arg in commands:
                op = command >> 24
                if op in (0x20, 0x31, 0x32):
                    hi, lo = next(commands)
                    arg = self.pointer(hi << 32 | lo)
                    if op == 0x20:
                        command = 0xFD000000 | (command & 0xFFFFFF)
                    elif op == 0x31:
                        command = 0x06000000
                    else:
                        count = (command >> 12) & 0xFF
                        command = 0x04000000 | count << 10 | (16 * count - 1)
                raw.extend(struct.pack('>II', command, arg))
        else:
            raise ValueError('Unknown roster resource ' + name)
        address = self.put(raw)
        self.addresses[name] = address
        return address

    def build(self, pilot, hue):
        path = f'roster/{pilot}'
        variant = f'{path}/v{hue}'
        roots = [self.resource(key) for key in (path+'/run', path+'/idle', variant+'/skeleton', variant+'/head')]
        struct.pack_into('>4I', self.data, 0, *roots)
        self.data.extend(bytes(-len(self.data) % 16))
        if len(self.data) > STRIDE:
            raise ValueError(f'{pilot} needs {len(self.data)} bytes in a {STRIDE}-byte model slot')
        return self.data


def model_banks(resources):
    names = {crc64(name): name for name in resources}
    return [{(pilot, hue): Model(resources, names, slot).build(pilot, hue)
             for pilot in PILOTS for hue in range(slot + 1)} for slot in range(4)]


def install_models(target, slots, banks, report=None):
    # A cached co-op build can predate the current cockpit head position.
    for offset, (original, fitted) in COCKPIT_HEAD_PATCHES.items():
        word, = struct.unpack_from('>I', target, offset)
        if word >> 16 != original >> 16:
            raise ValueError(f'Unexpected pilot mount instruction at {offset:#x}')
        struct.pack_into('>I', target, offset, fitted)
    if report and report['campaign_ram'] + report['campaign_image_bytes'] > TEXT_RAM:
        raise ValueError('Cartridge campaign overlaps roster memory')
    if target[HOOK:HOOK+8] != bytes.fromhex('0c0162e0 01873023'):
        raise ValueError('Unexpected US 1.1 scene overlay loader')
    if sha256(target[LOADER:LOADER+320]).hexdigest() != 'd131cff5c0d25ee0782f41b216d4064ecc58c478fef23eb4bcf8fb060774bb1a':
        raise ValueError('US 1.1 RMON allocation is occupied')
    ends = [src + row['size'] for rows in slots for row in rows for hues in row['sources'].values() for src in hues]
    ends.extend(row['defaultSource'] + row['size'] for rows in slots for row in rows if 'defaultSource' in row)
    cursor = (max(len(target[:TEXT_ROM].rstrip(b'\0')), *ends) + 15) & ~15
    if len(target) < SELECTION + 32:
        target.extend(bytes(SELECTION + 32 - len(target)))
    if cursor > TEXT_ROM or any(target[SELECTION:]):
        raise ValueError('Cartridge model selection table is occupied')
    for slot, bank in enumerate(banks):
        sources = {}
        for pilot in PILOTS:
            variants = []
            for hue in range(slot + 1):
                model = bank[pilot, hue]
                end = cursor + len(model)
                if end + 16 > TEXT_ROM:
                    raise ValueError('Roster models exceed cartridge storage')
                target[cursor:end] = model
                target[end:end+8] = struct.pack('>II', cursor, len(model))
                variants.append(end)
                cursor = end + 16
            sources[pilot] = variants
        offset = SELECTION + 8 * slot
        source = sources[DEFAULT[slot]][0]
        target[offset:offset+8] = target[source:source+8]
        slots[slot].append(dict(offset=offset, size=8, sources=sources))
    loader = (ROOT/'tools/n64/roster_loader.bin').read_bytes()
    if not 0 < len(loader) <= 320:
        raise ValueError('Invalid cartridge roster loader size')
    # Pass the canonical pointer to the original message / voice lookup, while
    # the resolver can set gRadioMsg to a longer selected caption.
    lookup = 0xC3490
    if target[lookup:lookup+8] != bytes.fromhex('3c028018 24425cbc'):
        raise ValueError('Unexpected US 1.1 reverse message lookup')
    struct.pack_into('>II', target, lookup, 0x08000000 | ((LOADER + 0x110 - 0xC00) >> 2), 0x3C028018)
    target[LOADER:LOADER+len(loader)] = loader
    struct.pack_into('>I', target, HOOK, 0x0C000000 | (LOADER - 0xC00) >> 2)
    struct.pack_into('>II', target, 0x10, *calculate_crcs(target))
