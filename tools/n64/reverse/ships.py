"""Port detailed ship rendering and the reused cloud opening to the cartridge."""
import math
import struct

from build_wolfen import manifest, skeleton_matrices, transform, TABLE
from build_bolse_rom import raw_segment
from n64_scenes import resize_asset, scene_memory


def upgrade_map_ship(rom):
    arwing, _ = raw_segment(rom, manifest('ast_arwing')[0])
    virtual = manifest('ast_map')[0]
    target, index = raw_segment(rom, virtual)
    old_size = len(target)
    matrices, _ = skeleton_matrices(arwing)
    textures = {}
    cache = set()
    triangles = 0
    stream = [(0xE7000000, 0), (0xB7000000, 0x20000)]

    def allocate(data):
        target.extend(bytes(-len(target) % 8))
        address = 0x06000000 | len(target)
        target.extend(data)
        return address

    def flatten(offset, active=()):
        if offset in active:
            raise ValueError('Recursive Wolfen display list')
        result = []
        for at in range(offset, len(arwing), 8):
            w0, w1 = struct.unpack_from('>II', arwing, at)
            if w0 >> 24 == 0xB8:
                return result
            if w0 >> 24 == 6:
                if w1 >> 24 != 3:
                    raise ValueError('Unexpected Wolfen display-list segment')
                result.extend(flatten(w1 & 0xffffff, (*active, offset)))
                if (w0 >> 16) & 255:
                    return result
            else:
                result.append((w0, w1))
        raise ValueError('Unterminated Wolfen display list')

    for offset, matrix in matrices.items():
        commands = flatten(offset)
        for i, (w0, w1) in enumerate(commands):
            op = w0 >> 24
            if op == 4:
                count, first = (w0 >> 10) & 63, (w0 >> 17) & 127
                if w1 >> 24 != 3 or first + count > 32:
                    raise ValueError('Invalid Wolfen vertex load')
                values = []
                for j in range(count):
                    v = list(struct.unpack_from('>hhhHhhBBBB', arwing, (w1 & 0xffffff) + j * 16))
                    x, y, z = transform(matrix, v[:3])
                    v[:3] = [round(-x * .9), round(z * .9), round((y + 22) * .9)]
                    normal = transform(matrix, [n if n < 128 else n - 256 for n in v[6:9]], False)
                    x, y, z = normal
                    normal = [-x, z, y]
                    length = math.sqrt(sum(n*n for n in normal)) or 1
                    v[6:9] = [round(n * 127 / length) & 255 for n in normal]
                    values.append(struct.pack('>hhhHhhBBBB', *v))
                w1 = allocate(b''.join(values))
                cache.update(range(first, first + count))
            elif op == 0xFD:
                if w1 >> 24 != 3:
                    raise ValueError('Unexpected Wolfen texture segment')
                load_pair = next((pair for pair in commands[i+1:] if pair[0] >> 24 in (0xF3, 0xFD)), None)
                if load_pair is None or load_pair[0] >> 24 != 0xF3:
                    raise ValueError('Wolfen texture must use LoadBlock')
                texels = ((load_pair[1] >> 12) & 0xfff) + 1
                size = (texels * (4 << ((w0 >> 19) & 3)) + 7) // 8
                key = (w1, size)
                if key not in textures:
                    start = w1 & 0xffffff
                    if start + size > len(arwing):
                        raise ValueError('Wolfen texture outside ship asset')
                    textures[key] = allocate(arwing[start:start+size])
                w1 = textures[key]
            elif op in (0xBF, 0xB1):
                for packed in ((w0 & 0xffffff, w1) if op == 0xB1 else (w1,)):
                    if any(((packed >> shift) & 255) // 2 not in cache for shift in (16, 8, 0)):
                        raise ValueError('Map ship uses an unloaded wing-root vertex')
                    triangles += 1
            stream.append((w0, w1))
    stream.append((0xB8000000, 0))
    if triangles < 100 or len(textures) < 2:
        raise ValueError('Detailed map ship is missing geometry or textures')
    address = allocate(b''.join(struct.pack('>II', *pair) for pair in stream))
    if struct.unpack_from('>I', target, 0x4a9f0)[0] != 0x06010000:
        raise ValueError('Expected the inherited map ship redirect')
    struct.pack_into('>II', target, 0x4a9f0, 0x06010000, address)
    target.extend(bytes(-len(target) % 16))
    rom.extend(bytes(-len(rom) % 16))
    start = len(rom)
    rom.extend(target)
    struct.pack_into('>4I', rom, TABLE + index*16, virtual, start, len(rom), 0)
    resize_asset(rom, virtual, virtual + old_size, virtual + len(target))
    scenes = scene_memory(rom)
    return dict(triangles=triangles, textures=len(textures), added_bytes=len(target)-old_size,
                display_list=address, minimum_scene_free_bytes=min(s['free_bytes'] for s in scenes))


def prepare(root, build, base_rom):
    build.mkdir(parents=True, exist_ok=True)
    hook = build / 'canopy.S'
    # The stock PLAY/INTRO checks precede this branch. t3 is the level; t1 remains live.
    hook.write_text('''.set noreorder
.set noat
.text
.globl Reverse_CloudCanopy
Reverse_CloudCanopy:
    beqz $t3,cloud
    addiu $at,$zero,19
    bne $t3,$at,ordinary
    nop
    lui $at,%hi(gVenomMissionPhase)
    lw $at,%lo(gVenomMissionPhase)($at)
    bnez $at,ordinary
    nop
cloud:
    j 0x800539c4
    nop
ordinary:
    j 0x80053a64
    nop
''')
    return dict(sources=[hook], include_dirs=[],
        hooks=[dict(space='engine', address=0x800539bc,
                    expected=[0x15600029, 0], target='Reverse_CloudCanopy')],
        # Native ActorTeamArwing_Draw also omits these two distance-only branches.
        patches=[dict(space='engine', address=address, expected=[expected], replacement=[0])
                 for address, expected in ((0x8005b3ec, 0x4500000a), (0x8005b404, 0x45000004))])
