"""Bounded RAM writes through the patched n64rd GameShark Pro client."""

import os
import subprocess
import tempfile


CLIENT_VERSION = "n64rd v0.2-midi1"
ROM_HEADER_ADDRESS = 0xB0000000
ROM_HEADER_SIZE = 64


class GameSharkError(RuntimeError):
    """The hardware client could not complete an operation."""


def _check_ram_range(address, length):
    if isinstance(address, bool) or not isinstance(address, int):
        raise ValueError("A GameShark address must be an integer")
    if isinstance(length, bool) or not isinstance(length, int) or not 1 <= length <= 32:
        raise ValueError("A GameShark visual value must contain 1 to 32 bytes")
    if address < 0x80000400 or address + length > 0x80780000:
        raise ValueError("A GameShark visual value must stay in game RDRAM")


class GameShark:
    def __init__(self, executable="n64rd", port="/dev/parport0", timeout=5.0):
        if not os.path.isabs(port):
            raise ValueError("The parallel port must be an absolute ppdev path")
        self.executable = executable
        self.port = port
        self.timeout = timeout
        self._checked_client = False

    def _run(self, arguments):
        try:
            process = subprocess.Popen(
                [self.executable] + arguments,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
            )
        except OSError as error:
            raise GameSharkError("Cannot start n64rd: {0}".format(error))
        try:
            stdout, stderr = process.communicate(timeout=self.timeout)
        except subprocess.TimeoutExpired:
            process.kill()
            process.communicate()
            raise GameSharkError(
                "n64rd timed out. The console may remain paused. If so, reset it before reconnecting."
            )
        except BaseException:
            process.kill()
            process.communicate()
            raise

        output = stdout.decode("utf-8", "replace")
        diagnostic = stderr.decode("utf-8", "replace").strip()
        if process.returncode or diagnostic:
            detail = diagnostic or output.strip() or "no diagnostic output"
            raise GameSharkError(
                "n64rd failed (exit {0}): {1}".format(process.returncode, detail)
            )
        return output

    def _check_client(self):
        if not self._checked_client:
            output = self._run(["-h"])
            if CLIENT_VERSION not in output.splitlines():
                raise GameSharkError(
                    "Use n64rd built with n64rd-midi.patch. The upstream "
                    "v0.2 client silently skips memory writes."
                )
            self._checked_client = True

    def probe(self):
        """Return the firmware version while the GameShark menu is open."""
        self._check_client()
        output = self._run(["-p", self.port, "-v"])
        versions = [line[10:].strip() for line in output.splitlines()
                    if line.startswith("Detected: ")]
        if len(versions) != 1 or not versions[0]:
            raise GameSharkError("n64rd did not report a firmware version")
        return versions[0]

    def _read_words(self, address, length):
        self._check_client()
        with tempfile.TemporaryDirectory(prefix="gameshark-midi-") as directory:
            filename = os.path.join(directory, "memory.bin")
            self._run([
                "-p", self.port, "-a", "0x{0:08X}".format(address),
                "-l", str(length), "-d" + filename,
            ])
            try:
                with open(filename, "rb") as source:
                    data = source.read(length + 1)
            except OSError as error:
                raise GameSharkError("Cannot read n64rd output: {0}".format(error))
        if len(data) != length:
            raise GameSharkError("n64rd returned an incomplete or oversized memory read")
        return data

    def read_header(self):
        """Read the 64-byte cartridge header using the 32-bit ROM command."""
        header = self._read_words(ROM_HEADER_ADDRESS, ROM_HEADER_SIZE)
        if header[:4] != b"\x80\x37\x12\x40":
            raise GameSharkError("Cartridge header does not have big-endian N64 byte order")
        return header

    def read(self, address, length):
        """Snapshot a visual value through aligned reads that resume the game."""
        _check_ram_range(address, length)
        start = address & ~3
        end = (address + length + 3) & ~3
        data = self._read_words(start, end - start)
        offset = address - start
        return data[offset:offset + length]

    def write(self, address, data):
        """Write one already validated visual value to cached game RDRAM."""
        if not isinstance(data, (bytes, bytearray)):
            raise ValueError("A GameShark visual write must contain bytes")
        _check_ram_range(address, len(data))
        self._check_client()
        with tempfile.TemporaryDirectory(prefix="gameshark-midi-") as directory:
            filename = os.path.join(directory, "value.bin")
            with open(filename, "wb") as destination:
                destination.write(data)
            self._run([
                "-p", self.port, "-a", "0x{0:08X}".format(address), "-w", filename,
            ])
