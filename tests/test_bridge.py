import asyncio
import hashlib
import ssl
import subprocess
import tempfile
import unittest
import zlib
from pathlib import Path
from types import SimpleNamespace

from bridge.sources.commander import decode, State
from bridge.sources.direct import session
from bridge.telemetry.fields import normalize
from bridge.bcapi.frame import HEADER, LIMIT, Message, ProtocolError, receive, send


def envelope(data):
    return b"\x0a" + bytes([len(data)]) + data


class Schema(unittest.TestCase):
    def test_multi_cache(self):
        raw = b""
        for key in range(1, 4):
            state = State()
            state.system.encapId = key
            data = state.SerializeToString()
            raw += envelope(bytes([8, key, 26, len(data)]) + data)
        self.assertEqual(list(decode(raw)), [1, 2, 3])
        with self.assertRaises(ValueError):
            decode(raw[:-1])

    def test_counters(self):
        state = State()
        radio = state.wireless.add(key=0)
        peer = radio.peer.add(mac=b"abc", signal=0)
        peer.stats.statsTimestampMillis = 100
        peer.stats.rxBytes = 100
        first = normalize(state, {})
        self.assertNotIn("gps", first)
        self.assertEqual(first["links"][0]["signal"], 0)
        self.assertNotIn("rssi", first["links"][0])
        for stamp, count, expected in [(100, 200, None), (1100, 200, 800), (1100, 5, None)]:
            peer.stats.statsTimestampMillis, peer.stats.rxBytes = stamp, count
            self.assertEqual(normalize(state, first)["links"][0]["stats"].get("rx_counter_bps"), expected)


class Frames(unittest.IsolatedAsyncioTestCase):
    async def test_fragment_and_coalesce(self):
        r = asyncio.StreamReader()
        raw = zlib.compress(Message(sequenceNumber=9).SerializeToString())
        frame = HEADER.pack(len(raw), 2, bytes(3)) + raw
        r.feed_data(frame[:3])
        asyncio.get_running_loop().call_soon(r.feed_data, frame[3:]+frame)
        for _ in range(2):
            self.assertEqual((await receive(r))[0].sequenceNumber, 9)

    async def test_bad_frames(self):
        for size, flag in [(LIMIT+1, 0), (-1, 0), (1, 3), (0, 0)]:
            r = asyncio.StreamReader()
            r.feed_data(HEADER.pack(size, flag, bytes(3)))
            with self.assertRaises(ProtocolError):
                await receive(r)
        r = asyncio.StreamReader()
        r.feed_eof()
        with self.assertRaises(EOFError):
            await receive(r)


class TLS(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cert, key = (Path(tmp.name)/n for n in ("cert", "key"))
        subprocess.run(["openssl","req","-x509","-newkey","ec","-pkeyopt","ec_paramgen_curve:P-256",
                        "-nodes","-subj","/CN=localhost","-keyout",key,"-out",cert],check=True,
                       stderr=subprocess.DEVNULL)
        cls.pin = hashlib.sha256(ssl.PEM_cert_to_DER_cert(cert.read_text())).digest()
        cls.context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        cls.context.load_cert_chain(cert, key)

    async def exercise(self, mode, hosts):
        records, errors, logins = [], [], []

        async def server(r, w):
            try:
                m = Message(sequenceNumber=0)
                m.auth.action = 0
                m.auth.challengeOrResponse = b"test"
                await send(w, m)
                request = (await receive(r))[0]
                self.assertEqual(request.auth.challengeOrResponse, hashlib.sha384(b"mocktest").digest())
                self.assertEqual(request.auth.role, request.auth.DESCRIPTOR.fields_by_name["role"].enum_type.values_by_name["VIEW"].number)
                logins.append(request.sequenceNumber)
                reply = Message(sequenceNumber=2)
                reply.authResult.status = int(mode != "deny")
                await send(w, reply)
                if mode == "deny":
                    return
                req = (await receive(r))[0]
                if mode == "retry" and len(logins) == 1:
                    return
                for i in range(2):
                    response = Message(sequenceNumber=3+i*2)
                    if mode == "watch":
                        self.assertTrue(req.HasField("watchRequest"))
                        response.watchResponse.isDelta = False
                        if i:
                            response.sequenceNumber = i
                            response.watchResponse.isDelta = True
                        response.watchResponse.state.system.encapId = 7
                    else:
                        if i:
                            req = (await receive(r))[0]
                        self.assertTrue(req.HasField("state"))
                        self.assertEqual(req.sequenceNumber, 3+2*i)
                        response.state.system.encapId = 7
                    await send(w, response)
            except Exception as e:
                errors.append(e)
            finally:
                w.close()

        async with await asyncio.start_server(server, hosts[0], 0, ssl=self.context) as srv:
            opts = SimpleNamespace(watch=1 if mode=="watch" else None, timeout=2,
                                   port=srv.sockets[0].getsockname()[1], ca=None, probe=False,
                                   compression=False, samples=2, interval=.01, retries=1)
            await asyncio.gather(*(session(host,self.pin,b"mock",opts,records.append) for host in hosts))
        self.assertFalse(errors, errors)
        self.assertEqual(len(logins), len(hosts)+int(mode=="retry"))
        self.assertEqual(len(records), 0 if mode=="deny" else 2*len(hosts))

    async def test_three_sessions(self):
        await self.exercise("poll", ["127.0.0.1"]*3)

    async def test_watch_ipv6(self):
        await self.exercise("watch", ["::1"])

    async def test_retry(self):
        await self.exercise("retry", ["127.0.0.1"])

    async def test_denied(self):
        await self.exercise("deny", ["127.0.0.1"])


class Delta(unittest.TestCase):
    def test_keyed_merge_and_delete(self):
        from bridge.bcapi.subscription import merge
        state = State()
        state.wireless.add(key=0, channel=11).peer.add(mac=b"a", signal=-60)
        state.wireless.add(key=1, channel=157)
        patch = State()
        p = patch.wireless.add(key=0).peer.add(mac=b"a", signal=-55)
        merge(state, patch)
        self.assertEqual(len(state.wireless), 2)
        self.assertEqual(state.wireless[0].channel, 11)
        self.assertEqual(state.wireless[0].peer[0].signal, -55)
        p.action = p.DESCRIPTOR.fields_by_name["action"].enum_type.values_by_name["DELETE"].number
        merge(state, patch)
        self.assertFalse(state.wireless[0].peer)

    def test_unkeyed_rejected(self):
        from bridge.bcapi.subscription import merge
        patch = State()
        patch.wireless.add(channel=11)
        with self.assertRaises(ProtocolError):
            merge(State(), patch)
