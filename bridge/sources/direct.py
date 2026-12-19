import asyncio
import ssl
import sys
import time
import zlib
from google.protobuf.message import DecodeError

from ..telemetry.metrics import Stream
from ..bcapi.subscription import Subscription, SequenceGap
from ..bcapi.auth import Denied, login
from ..bcapi.connection import connect
from ..bcapi.frame import ProtocolError, receive, send
from ..bcapi.schema import Message


async def poll(reader, writer, sequence):
    request = Message(sequenceNumber=sequence)
    request.state.SetInParent()
    started = time.monotonic_ns()
    await send(writer, request)
    frame = await receive(reader)
    msg = frame[0]
    if msg.sequenceNumber != sequence:
        raise SequenceGap("unexpected poll sequence")
    if not msg.state.ListFields() or any(r.status != r.SUCCESS for r in msg.stateResult):
        raise ProtocolError("state request failed")
    return frame, started


async def session(host, pin, password, args, emit):
    watch = args.watch
    failures = retries = received = gaps = 0
    while True:
        writer = None
        subscription = None
        try:
            async with asyncio.timeout(args.timeout):
                reader, writer = await connect(host, args.port, pin, args.ca)
                hello = (await receive(reader))[0]
                if args.probe:
                    if not hello.HasField("auth") or not hello.auth.challengeOrResponse:
                        raise ProtocolError("challenge missing")
                    emit(dict(source="probe", host=host, version=hello.auth.version,
                              sequence=hello.sequenceNumber, challenge_present=True))
                    return
                last = await login(reader, writer, hello, password, args.compression)
            print(host, "VIEW connected", file=sys.stderr)
            stream = Stream()
            sequence = 3
            if watch:
                subscription = Subscription(sequence, watch)
                await asyncio.wait_for(send(writer, subscription.request), args.timeout)
            while True:
                async with asyncio.timeout(args.timeout):
                    if subscription:
                        msg, arrival, wall, size = await receive(reader)
                        state, details = subscription.update(msg)
                    else:
                        frame, started = await poll(reader, writer, sequence)
                        msg, arrival, wall, size = frame
                        state, details = msg.state, dict(request_ms=(arrival-started)/1e6)
                failures = 0
                received += 1
                emit(stream.sample(state, arrival, wall, size, "watch" if watch else "poll",
                                   hello.auth.serial or None, host=host, connected=True,
                                   sequence=msg.sequenceNumber, sequence_step=msg.sequenceNumber-last,
                                   retries=retries, sequence_gaps=gaps, **details))
                last = msg.sequenceNumber
                if args.samples and received >= args.samples:
                    return
                sequence += 2
                if not watch:
                    await asyncio.sleep(max(0, args.interval-(time.monotonic_ns()-started)/1e9))
        except (ssl.SSLError, Denied) as exc:
            if isinstance(exc, (ssl.SSLEOFError, ssl.SSLZeroReturnError)):
                print(host, "TLS closed", file=sys.stderr)
            else:
                print(host, "TLS or VIEW rejected", type(exc).__name__, file=sys.stderr)
                return False
        except (OSError, EOFError, ProtocolError, DecodeError, zlib.error) as exc:
            gaps += int(isinstance(exc, SequenceGap))
            print(host, "disconnected", type(exc).__name__, "gaps", gaps, file=sys.stderr)
            if subscription and (isinstance(exc, (ProtocolError, TimeoutError)) or subscription.state is None):
                print(host, "switching to poll on a new connection", file=sys.stderr)
                watch = None
        finally:
            if writer:
                writer.close()
        if args.probe or (args.retries is not None and retries >= args.retries):
            return False
        retries += 1
        failures += 1
        await asyncio.sleep(min(30, 2 ** min(failures-1, 5)))
