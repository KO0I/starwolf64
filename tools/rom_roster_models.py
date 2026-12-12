"""Link the browser crew's display lists, animated rigs and cockpit heads for the cartridge."""
from hashlib import sha256
from pathlib import Path
import struct
from xml.etree import ElementTree

from build_wolfen import COCKPIT_HEAD_PATCHES, commands, crc64, manifest
from landmaster_assets import segment
from vitzy_cockpit import MOUNT
from comptool import calculate_crcs
from rom_roster import ART_PILOTS, DEFAULT, MARK_SLOT, PILOTS, STORY_ROLE
from rom_roster_dialogue import TEXT_ROM, TEXT_RAM
from vehicle_accents import tint_texture
from vehicle_accents_rom import ACCENT_ROM, TABLES, install_vehicle_accents, patch_formations

ROOT = Path(__file__).resolve().parents[1]
# Above the Original and Reverse campaign modules. Four independent DMA destinations.
MODEL_RAM = 0x007B0000
STRIDE = 0x14000
SELECTION = 0x2000000 - 32
HOOK = 0x598E8
LOADER = 0x2EE00


def upgrade_prepared_roles(rom, report):
    """Upgrade a complete v1 standalone cartridge whose descriptor mixed story roles and controllers."""
    target = bytearray(rom)
    for name, start, capacity, old_hash in (
            ('vehicle_accents', 0x2E540, 0x340, '171db133526b708b3a5140f21b474462155b0ed990e75385c875b8ecbd69b7cc'),
            ('roster_ships', 0x2E9C0, 0x280, '16dfcceb523277aa3204e72a3cffae480784f1e283e6486cc6ab2ee0d95f2ed8'),
            ('roster_loader', LOADER, 320, '57f1d1b05e150e75bf4aa658fb43849436a5ebcdc963779412cd893e70b8149a')):
        code = (ROOT / 'tools/n64' / (name + '.bin')).read_bytes()
        if len(code) > capacity or sha256(rom[start:start + capacity]).hexdigest() != old_hash:
            raise ValueError('Unknown prepared cartridge routine ' + name)
        target[start:start + len(code)] = code
    from vehicle_accents_rom import patch_cockpit_face
    patch_cockpit_face(target)

    symbols = report['campaign_symbols']
    module = report['campaign_rom'] - report['campaign_ram']
    marker = module + symbols['crewSlot.0']
    if struct.unpack_from('>4I', rom, marker) != (0, 1, 3, 2):
        raise ValueError('Unexpected prepared cartridge marker order')
    struct.pack_into('>4I', target, marker, *MARK_SLOT)

    slots = [[], [], [], []]
    for index, rows in enumerate(report['roster_slots']):
        # Co-op IDs, colors and model DMA destinations have always been per controller.
        controller_rows = {module + symbols['gCoopPilotIds'] + index,
                           module + symbols['gCoopPilotColors'] + 3 * index, SELECTION + 8 * index}
        for row in rows:
            offset, size = row['offset'], row['size']
            slot = index if offset in controller_rows else STORY_ROLE.index(index)
            if 'defaultSource' in row:
                row = {**row, 'defaultSourcePilots': ART_PILOTS}
                source = row['defaultSource']
            else:
                source = row['sources'][DEFAULT[slot]][0]
            width = row.get('rowBytes', size)
            stride = row.get('stride', width)
            for y in range(size // width):
                start = offset + y * stride
                target[start:start + width] = rom[source + y * width:source + (y + 1) * width]
            slots[slot].append(row)
    struct.pack_into('>II', target, 0x10, *calculate_crcs(target))
    return target, slots


class Model:
    def __init__(self, resources, names, slot):
        self.hue = 0
        self.resources = resources
        self.names = names
        self.base = MODEL_RAM + slot * STRIDE
        self.data = bytearray(24)  # run, idle, skeleton, head, associated ship, accent table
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
            raw = tint_texture(name, data[80:], self.hue)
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
                        start = ((command >> 1) & 127) - count
                        command = 0x04000000 | start << 17 | count << 10 | (16 * count - 1)
                raw.extend(struct.pack('>II', command, arg))
        else:
            raise ValueError('Unknown roster resource ' + name)
        address = self.put(raw)
        self.addresses[name] = address
        return address

    def original_ship(self, name, allies):
        data, fields = allies
        symbols = {int(f['offset'], 16) & 0xffffff: f for f in fields.values() if 'offset' in f}
        body = bytearray()
        copied = {}
        for op, arg in commands(data, int(fields[name]['offset'], 16) & 0xffffff):
            if op >> 24 in (0x04, 0xFD):
                offset = arg & 0xffffff
                if op >> 24 == 4:
                    size = ((op >> 10) & 63) * 16
                else:
                    texture = symbols[offset]
                    if texture['format'] != 'RGBA16':
                        raise ValueError(f'Unexpected {name} texture format at {offset:#x}')
                    size = int(texture['width']) * int(texture['height']) * 2
                if (offset, size) not in copied:
                    raw = data[offset:offset + size]
                    if op >> 24 == 0xFD:
                        raw = tint_texture('ast_allies/' + texture['symbol'], raw, self.hue)
                    copied[offset, size] = self.put(raw)
                arg = copied[offset, size]
            elif op >> 24 == 0x06:
                raise ValueError(f'Unexpected nested display list in {name}')
            body.extend(struct.pack('>II', op, arg))
        # vitzy_exhaust.S recognizes Vitzy's composite hull by its opening DL call.
        if body[:4] == bytes.fromhex('06000000'):
            raise ValueError(f'{name} has the same display-list signature as Vitzy')
        return self.put(body)

    def ship(self, pilot, head, allies):
        if pilot in ('bill', 'katt'):
            return self.original_ship({'bill': 'aBillShipDL', 'katt': 'aKattShipDL'}[pilot], allies)
        if pilot == 'vitzy':
            hull = self.resource('ships/vitzy_fighter/HullDL')
            glass = self.resource('ships/vitzy_fighter/CanopyFullDL')
            # Match the native pilot mount. N64 matrices store
            # all signed integer halves first, then their fractional halves.
            scale = 1.0 / 70.925
            values = [scale, 0, 0, 0, 0, scale, 0, 0, 0, 0, scale, 0, 0, MOUNT['SEAT_Y'], MOUNT['SEAT_Z'], 1]
            fixed = [round(v * 65536) for v in values]
            matrix = self.put(struct.pack('>32H', *(v >> 16 & 65535 for v in fixed), *(v & 65535 for v in fixed)))
            return self.put(struct.pack('>14I', 0x06000000, hull, 0x01040040, matrix,
                                        0x06000000, head, 0xBD000000, 0, 0xFA000000, 0xFFFFFF8C,
                                        0x06000000, glass, 0xB8000000, 0))
        return 0

    def build(self, pilot, hue, allies):
        self.hue = hue
        path = f'roster/{pilot}'
        variant = f'{path}/v{hue}'
        roots = [self.resource(key) for key in (path+'/run', path+'/idle', variant+'/skeleton', variant+'/head')]
        struct.pack_into('>6I', self.data, 0, *roots, self.ship(pilot, roots[3], allies), TABLES[hue])
        self.data.extend(bytes(-len(self.data) % 16))
        if len(self.data) > STRIDE:
            raise ValueError(f'{pilot} needs {len(self.data)} bytes in a {STRIDE}-byte model slot')
        return self.data


def model_banks(resources, source, pilots=PILOTS):
    virtual, fields = manifest('ast_allies')
    allies = segment(source, virtual)[3], fields
    names = {crc64(name): name for name in resources}
    return [{(pilot, hue): Model(resources, names, slot).build(pilot, hue, allies)
             for pilot in pilots for hue in range(slot + 1)} for slot in range(4)]


def refresh_vitzy_models(target, slots, resources, source):
    """Repack the contiguous model banks in a prepared cartridge with the current Vitzy rigs."""
    vitzy = model_banks(resources, source, ('vitzy',))
    records = []
    selections = {}
    for slot, rows in enumerate(slots):
        row = next(row for row in rows if row['offset'] == SELECTION + 8 * slot)
        selected = target[row['offset']:row['offset'] + 8]
        for pilot, addresses in row['sources'].items():
            for hue, descriptor in enumerate(addresses):
                start, size = struct.unpack_from('>II', target, descriptor)
                if not (0 < size <= STRIDE and start + size == descriptor and descriptor + 16 <= ACCENT_ROM):
                    raise ValueError('Invalid prepared cartridge model descriptor')
                data = vitzy[slot][pilot, hue] if pilot == 'vitzy' else target[start:descriptor]
                records.append((start, descriptor, data, addresses, hue))
                if target[descriptor:descriptor+8] == selected:
                    selections[slot] = addresses, hue
    records.sort(key=lambda record: record[0])
    if any(a[1] + 16 != b[0] for a, b in zip(records, records[1:])) or len(selections) != 4:
        raise ValueError('Unexpected prepared cartridge model layout')
    start = records[0][0]
    old_end = records[-1][1] + 16
    end = start + sum(len(record[2]) + 16 for record in records)
    if end > ACCENT_ROM or any(target[old_end:end]):
        raise ValueError('Updated Vitzy models exceed the cartridge model allocation')
    for _, _, data, addresses, hue in records:
        descriptor = start + len(data)
        target[start:descriptor] = data
        struct.pack_into('>II8x', target, descriptor, start, len(data))
        addresses[hue] = descriptor
        start = descriptor + 16
    if end < old_end:
        target[end:old_end] = bytes(old_end - end)
    for slot, (addresses, hue) in selections.items():
        descriptor = addresses[hue]
        target[SELECTION + slot * 8:SELECTION + slot * 8 + 8] = target[descriptor:descriptor + 8]
    struct.pack_into('>II', target, 0x10, *calculate_crcs(target))


def install_ship_renderer(target):
    # This unused retail RMON allocation ends where the co-op loader begins.
    start, limit = 0x2E9C0, 0x2EC40
    if sha256(target[start:limit]).hexdigest() != '6a4bf2c9e058a07d5b7234adb5025b21c741fdffa15f87c98867959144e5286b':
        raise ValueError('Cartridge crew ship renderer allocation is occupied')
    code = (ROOT / 'tools/n64/roster_ships.bin').read_bytes()
    if not 0 < len(code) <= limit - start:
        raise ValueError('Cartridge crew ship renderer exceeds its allocation')
    target[start:start + len(code)] = code
    for offset, entry, original in (
        (0x54258, 0x00, '27bdfe30 afbf002c'),  # Display_ArwingWings, including the title
        (0x5BF88, 0x10, '27bdffb8 afbf0014'),  # ActorTeamArwing_Draw
        (0x761EC, 0x20, '3c0e8017 91ce7c98'),  # EVID_TEAMMATE's direct draw
        (0x54A1C, 0x30, '90e2049c 24030002'),  # Competitive Versus fighter
        (0x53484, 0x250, '27bdff98 afb10020'),  # Player's Story or co-op Landmaster
    ):
        if target[offset:offset + 8] != bytes.fromhex(original):
            raise ValueError(f'Unexpected US 1.1 crew ship draw instructions at {offset:#x}')
        struct.pack_into('>II', target, offset, 0x08000000 | ((start + entry - 0xC00) >> 2), 0)


def install_models(target, slots, banks, report=None, *, pilots=PILOTS, defaults=DEFAULT, reverse=False):
    # A cached co-op build can predate the current cockpit head position.
    for offset, (original, fitted) in COCKPIT_HEAD_PATCHES.items():
        word, = struct.unpack_from('>I', target, offset)
        if word >> 16 != original >> 16:
            raise ValueError(f'Unexpected pilot mount instruction at {offset:#x}')
        struct.pack_into('>I', target, offset, fitted)
    reserved = MODEL_RAM | 0x80000000 if reverse else TEXT_RAM
    if report and report['campaign_ram'] + report['campaign_image_bytes'] > reserved:
        raise ValueError('Cartridge campaign overlaps roster memory')
    if target[HOOK:HOOK+8] != bytes.fromhex('0c0162e0 01873023'):
        raise ValueError('Unexpected US 1.1 scene overlay loader')
    if sha256(target[LOADER:LOADER+320]).hexdigest() != 'd131cff5c0d25ee0782f41b216d4064ecc58c478fef23eb4bcf8fb060774bb1a':
        raise ValueError('US 1.1 RMON allocation is occupied')
    ends = [src + row['size'] for rows in slots for row in rows for hues in row['sources'].values() for src in hues]
    ends.extend(row['defaultSource'] + row['size'] for rows in slots for row in rows if 'defaultSource' in row)
    cursor = (max([len(target[:TEXT_ROM].rstrip(b'\0')), *ends]) + 15) & ~15
    if len(target) < SELECTION + 32:
        target.extend(bytes(SELECTION + 32 - len(target)))
    if cursor > TEXT_ROM or any(target[SELECTION:]):
        raise ValueError('Cartridge model selection table is occupied')
    cursor = patch_formations(target, cursor)
    for slot, bank in enumerate(banks):
        sources = {}
        for pilot in pilots:
            variants = []
            for hue in range(slot + 1):
                model = bank[pilot, hue]
                end = cursor + len(model)
                if end + 16 > ACCENT_ROM:
                    raise ValueError('Roster models exceed cartridge storage')
                target[cursor:end] = model
                target[end:end+8] = struct.pack('>II', cursor, len(model))
                variants.append(end)
                cursor = end + 16
            sources[pilot] = variants
        offset = SELECTION + 8 * slot
        source = sources[defaults[slot]][0]
        target[offset:offset+8] = target[source:source+8]
        slots[slot].append(dict(offset=offset, size=8, sources=sources))
    install_ship_renderer(target)
    install_vehicle_accents(target, report)
    loader_name = 'roster_reverse_loader.bin' if reverse else 'roster_loader.bin'
    loader = (ROOT / 'tools/n64' / loader_name).read_bytes()
    if not 0 < len(loader) <= 320:
        raise ValueError('Invalid cartridge roster loader size')
    if not reverse:
        # Pass the canonical pointer to the original message / voice lookup, while
        # the resolver can set gRadioMsg to a longer selected caption.
        lookup = 0xC3490
        if target[lookup:lookup+8] != bytes.fromhex('3c028018 24425cbc'):
            raise ValueError('Unexpected US 1.1 reverse message lookup')
        struct.pack_into('>II', target, lookup, 0x08000000 | ((LOADER + 0x110 - 0xC00) >> 2), 0x3C028018)
    target[LOADER:LOADER+len(loader)] = loader
    struct.pack_into('>I', target, HOOK, 0x0C000000 | (LOADER - 0xC00) >> 2)
    struct.pack_into('>II', target, 0x10, *calculate_crcs(target))
