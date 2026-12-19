import getpass
import hashlib
import os
import sys

from .frame import ProtocolError, receive, send
from .schema import Message

class Denied(Exception):
    pass


async def login(reader, writer, hello, password, compression=False):
    if not hello.HasField("auth") or not hello.auth.challengeOrResponse:
        raise ProtocolError("no challenge")
    request = Message(sequenceNumber=1)
    request.auth.action = request.auth.LOGIN
    request.auth.role = request.auth.DESCRIPTOR.fields_by_name["role"].enum_type.values_by_name["VIEW"].number
    request.auth.challengeOrResponse = hashlib.sha384(password + hello.auth.challengeOrResponse).digest()
    request.auth.compressionMask = 2 if compression else 0
    await send(writer, request)
    response = (await receive(reader))[0]
    if not response.HasField("authResult") or response.authResult.status != response.authResult.SUCCESS:
        raise Denied("VIEW login failed")
    return response.sequenceNumber


def read_password(host, path=None):
    if path:
        with path.open("rb") as f:
            info = os.fstat(f.fileno())
            if info.st_uid != os.getuid() or info.st_mode & 0o077:
                sys.exit("require private file (chmod 600)")
            value = f.read().rstrip(b"\r\n")
    else:
        value = getpass.getpass(f"{host} VIEW: ").encode("latin1")
    if not value:
        sys.exit("empty VIEW password")
    return value


def read_passwords(a):
    if a.source != "direct":
        return []
    if a.password_file and len(a.hosts) != 1 and not a.probe:
        sys.exit("password file requires one host")
    return [b"" if a.probe else read_password(host, a.password_file) for host in a.hosts]
