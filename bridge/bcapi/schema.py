from importlib.metadata import distribution
from pathlib import Path

from importlib.metadata import version

if int(version("protobuf").split(".")[0]) < 6:
    raise RuntimeError("Use the dedicated bridge environment per README (protobuf >= 6)")

from google.protobuf import descriptor_pb2, descriptor_pool, message_factory
from .protobuf import descriptor_bytes


def load_message():
    directory = Path(distribution("rajant-api").locate_file("rajant_api"))
    pool = descriptor_pool.DescriptorPool()

    def load(name):
        try:
            pool.FindFileByName(name)
        except KeyError:
            raw = descriptor_bytes(directory / (Path(name).stem + "_pb2.py"))
            for dependency in descriptor_pb2.FileDescriptorProto.FromString(raw).dependency:
                load(dependency)
            pool.AddSerializedFile(raw)

    load("Message.proto")
    return message_factory.GetMessageClass(pool.FindMessageTypeByName("rajant.bc.proto.BCMessage"))


Message = load_message()
