"""Encode the selected crew's radio lines in the native/browser message resources."""
import struct

from roster_dialogue import message_variants


def install(resources):
    for path, resource in resources.items():
        if not path.startswith('ast_radio/gMsg_ID_'):
            continue
        message_id = int(path.rsplit('_', 1)[1])
        count, = struct.unpack_from('<I', resource, 64)
        glyphs = struct.unpack_from(f'<{count}H', resource, 68)
        end = 68 + count * 2
        if len(resource) != end and resource[end:end + 4] not in (b'CRW1', b'CRW2'):
            raise ValueError(f'Unexpected message trailer in {path}')
        variants = message_variants(message_id, glyphs)
        if variants is None:
            resources[path] = resource[:end]
            continue
        slot, lines = variants
        trailer = bytearray(struct.pack('<4sH', b'CRW2', slot))
        for line in lines:
            if tuple(line) == glyphs:
                trailer.extend(struct.pack('<H', 0))
            else:
                trailer.extend(struct.pack(f'<H{len(line)}H', len(line), *line))
        resources[path] = resource[:end] + trailer
