import asyncio
import sys

from .bcapi.auth import read_passwords
from .options import parse
from .output.stream import output_stream
from .sources.commander import collect
from .sources.direct import session


async def run(options):
    passwords = read_passwords(options)
    async with output_stream(options.web, options.terminal, options.ros2) as emit:
        if options.source == "commander":
            await collect(options.path, emit, options.samples, options.interval)
            return 0
        sessions = [
            session(host, options.pin[i] if options.pin else None, passwords[i], options, emit)
            for i, host in enumerate(options.hosts)
        ]
        return int(False in await asyncio.gather(*sessions))


if __name__ == "__main__":
    try:
        sys.exit(asyncio.run(run(parse())))
    except KeyboardInterrupt:
        sys.exit(130)
