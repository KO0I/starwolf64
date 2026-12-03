"""Exercise cartridge-patch extents and reconstructed 32 MiB output."""
import base64
import hashlib
import json
import struct
import unittest

from rom_patch import create_patch, DMA_TABLE


class RomPatchTests(unittest.TestCase):
    def test_32_mib_reconstruction_and_merged_writes(self):
        source = bytearray(0xC00000)
        source[0x1000:0x1010] = b'original-segment'
        struct.pack_into('>4I', source, DMA_TABLE, 0x123400, 0x1000, 0x1010, 0)
        target = source + bytes(0x2000000 - len(source))
        destination = 0x1000000
        target[destination:destination + 16] = source[0x1000:0x1010]
        struct.pack_into('>4I', target, DMA_TABLE, 0x123400, destination, destination + 16, 0)
        target[destination + 2] = 42
        target[destination + 5] = 43
        target[-1] = 99
        patch = json.loads(create_patch(source, target))
        actual = source + bytes(len(target) - len(source))
        for index, start in patch['segments']:
            _, old, end, compressed = struct.unpack_from('>4I', source, DMA_TABLE + index * 16)
            self.assertFalse(compressed)
            actual[start:start + end - old] = source[old:end]
        previous_end = 0
        for start, encoded in patch['writes']:
            payload = base64.b64decode(encoded)
            self.assertGreaterEqual(start, previous_end)
            self.assertLessEqual(start + len(payload), len(actual))
            actual[start:start + len(payload)] = payload
            previous_end = start + len(payload)
        self.assertEqual(actual, target)
        self.assertEqual(patch['target']['sha256'], hashlib.sha256(target).hexdigest())
        self.assertTrue(any(start == destination + 2 and len(base64.b64decode(data)) == 4 for start, data in patch['writes']))

    def test_unsupported_sizes(self):
        with self.assertRaisesRegex(ValueError, '12 MiB'):
            create_patch(bytes(4), bytes(0x1000000))
        with self.assertRaisesRegex(ValueError, '16 or 32'):
            create_patch(bytes(0xC00000), bytes(0x1000001))

    def test_invalid_relocations(self):
        source = bytearray(0xC00000)
        struct.pack_into('>4I', source, DMA_TABLE, 0x123400, 0x1000, 0x1010, 0)
        for record in ((0x123401,0xC00100,0xC00110,0), (0x123400,0xC00100,0xC00110,1),
                       (0x123400,0x1000,0x1010,0), (0x123400,0xC00100,0x2000001,0)):
            target = source + bytes(0x2000000 - len(source))
            struct.pack_into('>4I', target, DMA_TABLE, *record)
            if record == (0x123400,0x1000,0x1010,0):
                struct.pack_into('>I', target, DMA_TABLE + 8, 0x1020)
            with self.subTest(record=record), self.assertRaisesRegex(ValueError, 'Unsupported DMA relocation'):
                create_patch(source, target)


if __name__ == '__main__':
    unittest.main()
