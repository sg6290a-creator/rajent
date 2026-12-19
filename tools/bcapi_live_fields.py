import argparse
import asyncio
import math
from pathlib import Path

from google.protobuf.descriptor_pb2 import FieldDescriptorProto
from google.protobuf.message import DecodeError

from bridge.bcapi.auth import Denied, login, read_password
from bridge.bcapi.connection import connect
from bridge.bcapi.frame import ProtocolError, receive
from bridge.sources.direct import poll


def collect_present(message, prefix="state", output=None):
    if output is None:
        output = {}
    for field, value in message.ListFields():
        path = f"{prefix}.{field.name}" + ("[]" if field.is_repeated else "")
        descriptor = field.message_type or field.enum_type
        kind = descriptor.full_name if descriptor else FieldDescriptorProto.Type.Name(field.type)[5:].lower()
        output[path] = (kind, "repeated" if field.is_repeated else "singular")
        if field.message_type:
            for item in value if field.is_repeated else (value,):
                collect_present(item, path, output)
    return output


async def inspect_state(args, password):
    fields = {}
    reader, writer = await asyncio.wait_for(connect(args.host, args.port, args.pin, args.ca), 8)
    try:
        async with asyncio.timeout(8):
            hello = (await receive(reader))[0]
            await login(reader, writer, hello, password)
        for i in range(args.samples):
            if i:
                await asyncio.sleep(args.interval)
            frame, _ = await asyncio.wait_for(poll(reader, writer, 3 + 2*i), 8)
            collect_present(frame[0].state, output=fields)
    finally:
        writer.close()
    return fields


def main():
    parser = argparse.ArgumentParser(description="List observed BCAPI state paths and types only")
    parser.add_argument("--host")
    parser.add_argument("--port", type=int, default=2300)
    trust = parser.add_mutually_exclusive_group()
    trust.add_argument("--pin")
    trust.add_argument("--ca")
    parser.add_argument("--password-file", type=Path)
    parser.add_argument("--samples", type=int, default=1)
    parser.add_argument("--interval", type=float, default=1)
    args = parser.parse_args()
    if args.samples < 1 or not math.isfinite(args.interval) or args.interval < 0:
        parser.error("invalid samples or interval")
    try:
        if not args.host:
            args.host = Path(".local/host").read_text().strip()
            if not args.pin and not args.ca:
                args.pin = Path(".local/pin").read_text().strip()
        if args.pin is not None:
            args.pin = bytes.fromhex(args.pin.replace(":", ""))
            if len(args.pin) != 32:
                parser.error("expected a SHA256 fingerprint")
        password = read_password(args.host, args.password_file)
        fields = asyncio.run(inspect_state(args, password))
    except (OSError, EOFError, ValueError, Denied, ProtocolError, DecodeError) as error:
        parser.exit(1, f"Field inspection failed ({type(error).__name__})\n")
    for path, (kind, cardinality) in sorted(fields.items()):
        print(path, kind, cardinality, sep="\t")


if __name__ == "__main__":
    main()
