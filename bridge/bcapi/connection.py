import asyncio
import hashlib
import hmac
import socket
import ssl

from .auth import Denied

async def connect(host, port, pin, ca=None):
    context = ssl.create_default_context(cafile=ca)
    if pin:
        context.check_hostname = False
        context.verify_mode = ssl.CERT_NONE
    reader, writer = await asyncio.open_connection(
        host, port, ssl=context, server_hostname=host.split("%")[0])
    tls = writer.get_extra_info("ssl_object")
    if pin and not hmac.compare_digest(hashlib.sha256(tls.getpeercert(True)).digest(), pin):
        writer.close()
        raise Denied("certificate pin mismatch")
    writer.get_extra_info("socket").setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    return reader, writer
