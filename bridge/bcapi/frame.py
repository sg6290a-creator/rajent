import struct
import time
import zlib

from .schema import Message

HEADER = struct.Struct(">iB3s")
LIMIT = 8 * 1024 * 1024


class ProtocolError(Exception):
    pass


async def receive(reader):
    size, flag, reserved = HEADER.unpack(await reader.readexactly(HEADER.size))
    if not 0 < size <= LIMIT or flag not in (0, 2) or reserved != bytes(3):
        raise ProtocolError("invalid header")
    data = await reader.readexactly(size)
    arrival = time.monotonic_ns()
    wall = time.time_ns()
    if flag == 2:
        decoder = zlib.decompressobj()
        data = decoder.decompress(data, LIMIT + 1)
        if len(data) > LIMIT or not decoder.eof or decoder.unused_data:
            raise ProtocolError("invalid compressed frame")
    msg = Message.FromString(data)
    if not msg.IsInitialized():
        raise ProtocolError("missing required fields")
    return msg, arrival, wall, size + HEADER.size


async def send(writer, msg):
    data = msg.SerializeToString()
    writer.write(HEADER.pack(len(data), 0, bytes(3)))
    writer.write(data)
    await writer.drain()
