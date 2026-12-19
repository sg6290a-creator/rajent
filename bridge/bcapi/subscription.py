from .frame import ProtocolError
from .schema import Message

PATHS = ("system.encapId", "system.uptime", "system.bootCounter", "system.version",
         "system.ipv4.address", "system.ipv6.address", "system.clockTime",
         "system.cpuTimestampMillis", "system.sensors.voltage", "wireless", "wired",
         "instamesh", "gps", "battery")


def merge(target, patch):
    for field, value in patch.ListFields():
        name = field.name
        if not field.is_repeated:
            if field.message_type:
                merge(getattr(target, name), value)
            else:
                setattr(target, name, value)
            continue
        items = getattr(target, name)
        if not field.message_type:
            raise ProtocolError("unknown repeated scalar")
        for change in value:
            schema = change.DESCRIPTOR.fields_by_name
            action = "ADD"
            if "action" in schema and change.HasField("action"):
                action = schema["action"].enum_type.values_by_number[change.action].name
            if action == "DELETE_ALL":
                del items[:]
                continue
            key = next((k for k in ("key", "mac", "frequency") if k in schema), None)
            if not key or not change.HasField(key):
                raise ProtocolError("missing delta key")
            index = next((i for i, item in enumerate(items)
                          if item.HasField(key) and getattr(item,key) == getattr(change,key)), None)
            if action == "DELETE":
                if index is not None:
                    del items[index]
            else:
                merge(items.add() if index is None else items[index], change)


class SequenceGap(ProtocolError):
    pass


class Subscription:
    def __init__(self, sequence, interval):
        self.request = Message(sequenceNumber=sequence)
        for path in PATHS:
            self.request.watchRequest.watchObject.add(messagePath=path, interval=interval)
        self.state = None
        self.expected = sequence

    def update(self, message):
        response = message.watchResponse
        if not response.state.ListFields():
            raise ProtocolError("empty watch response")
        if message.sequenceNumber != self.expected:
            raise SequenceGap("push sequence discontinuity")
        if self.state is None:
            if response.isDelta:
                raise ProtocolError("missing initial state")
            self.registration = response.registrationId
            self.expected = 1
        else:
            if response.registrationId != self.registration:
                raise ProtocolError("registration changed")
            self.expected += 1
        if response.isDelta:
            merge(self.state, response.state)
        else:
            self.state = response.state
        return self.state, dict(delta=response.isDelta,
                                changed=[f.name for f, _ in response.state.ListFields()])
