"""Access fixed game parameters through ares's documented live memory API."""

import binascii
import errno
import socket
import time


class AresLinkError(RuntimeError):
    """The local emulator could not complete a parameter operation."""


def _frame(payload):
    return b'$' + payload + b'#' + ('{0:02x}'.format(sum(payload) & 255)).encode('ascii')


def _connect(port):
    # ares closes its listener for each client and reopens it after detach.
    deadline = time.monotonic() + 1
    while True:
        for host in ('::1', '127.0.0.1'):
            try:
                return socket.create_connection((host, port), timeout=2.0)
            except OSError as error:
                last_error = error
        if last_error.errno != errno.ECONNREFUSED or time.monotonic() >= deadline:
            raise last_error
        time.sleep(0.05)


class AresLink:
    def __init__(self, port, profile):
        if type(port) is not int or not 1 <= port <= 65535:
            raise ValueError('The ares port must be an integer from 1 to 65535')
        self._writes = frozenset((effect.address, effect.size)
                                 for effect in profile.EFFECTS.values())
        self._reads = self._writes | frozenset((address, len(data))
                                              for address, data in profile.CHECKS)
        self._buffer = b''
        self._socket = None
        try:
            self._socket = _connect(port)
            self._socket.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            # ares accepts live memory requests after this byte without halting.
            self._socket.sendall(b'+')
        except OSError as error:
            self._abandon()
            raise AresLinkError('Cannot connect to local ares: {0}'.format(error))

    def _take(self, size, deadline):
        while len(self._buffer) < size:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise AresLinkError('Timed out waiting for ares')
            self._socket.settimeout(remaining)
            data = self._socket.recv(4096)
            if not data:
                raise AresLinkError('ares closed the connection')
            self._buffer += data
        result, self._buffer = self._buffer[:size], self._buffer[size:]
        return result

    def _exchange(self, payload):
        if self._socket is None:
            raise AresLinkError('The ares connection is closed')
        try:
            self._socket.settimeout(2.0)
            self._socket.sendall(_frame(payload))
            deadline = time.monotonic() + 2.0
            start = self._take(1, deadline)
            while start == b'+':
                start = self._take(1, deadline)
            if start != b'$':
                raise AresLinkError('ares sent an invalid packet prefix')
            response = bytearray()
            while True:
                value = self._take(1, deadline)
                if value == b'#':
                    break
                if len(response) >= 128:
                    raise AresLinkError('ares sent an oversized parameter response')
                response.extend(value)
            checksum = self._take(2, deadline)
            if any(value not in b'0123456789abcdefABCDEF' for value in checksum):
                raise AresLinkError('ares sent a malformed checksum')
            if sum(response) & 255 != int(checksum, 16):
                raise AresLinkError('ares response checksum did not match')
            self._socket.sendall(b'+')
            return bytes(response)
        except OSError as error:
            self._abandon()
            raise AresLinkError('ares communication failed: {0}'.format(error))
        except BaseException:
            self._abandon()
            raise

    def _invalid_response(self, message):
        self._abandon()
        raise AresLinkError(message)

    def _read_block(self, address, size):
        response = self._exchange(('m{0:x},{1:x}'.format(address, size)).encode('ascii'))
        if len(response) != size * 2:
            self._invalid_response('ares did not return the complete parameter block')
        try:
            return binascii.unhexlify(response)
        except (binascii.Error, ValueError):
            self._invalid_response('ares returned invalid memory bytes')

    def read_header(self):
        return self._read_block(0xB0000000, 64)

    def read(self, address, size):
        if type(address) is not int or type(size) is not int or (address, size) not in self._reads:
            raise ValueError('Read must name an exact parameter or scene check from this profile')
        return self._read_block(address, size)

    def write(self, address, data):
        if (type(address) is not int or not isinstance(data, (bytes, bytearray)) or
                (address, len(data)) not in self._writes):
            raise ValueError('Write must match an exact parameter block from this profile')
        payload = 'M{0:x},{1:x}:'.format(address, len(data)).encode('ascii')
        if self._exchange(payload + binascii.hexlify(data)) != b'OK':
            self._invalid_response('ares did not accept the parameter write')

    def _abandon(self):
        connection, self._socket = self._socket, None
        if connection is not None:
            try:
                connection.settimeout(0.2)
                connection.sendall(_frame(b'D'))
                connection.shutdown(socket.SHUT_WR)
            except OSError:
                pass
            finally:
                connection.close()
        self._buffer = b''

    def close(self):
        connection = self._socket
        if connection is None:
            return
        try:
            self._exchange(b'D')
        except AresLinkError:
            pass
        finally:
            connection.close()
            self._socket = None
            self._buffer = b''
