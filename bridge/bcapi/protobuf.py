import ast


def varint(buf, i):
    n = shift = 0
    while i < len(buf):
        b = buf[i]; i += 1
        n |= (b & 127) << shift
        if not b & 128:
            return n, i
        shift += 7
        if shift > 70: raise ValueError('Invalid varint')
    raise ValueError('Truncated varint')

def fields(buf):
    result = {}
    i = 0
    while i < len(buf):
        tag, i = varint(buf, i)
        num, wire = tag >> 3, tag & 7
        if num == 0: raise ValueError('Invalid field number')
        if wire == 0: val, i = varint(buf, i)
        elif wire == 2:
            n, i = varint(buf, i)
            if i + n > len(buf): raise ValueError('Truncated length-delimited value')
            val = buf[i:i+n]; i += n
        elif wire in (1,5):
            n = 8 if wire == 1 else 4
            if i + n > len(buf): raise ValueError('Truncated fixed value')
            val = buf[i:i+n]; i += n
        else: raise ValueError(f'Unsupported wire type {wire}')
        result.setdefault(num, []).append(val)
    return result

def descriptor_bytes(path):
    tree = ast.parse(path.read_text(encoding='utf-8'))
    for node in ast.walk(tree):
        if (isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute)
            and node.func.attr == 'AddSerializedFile' and node.args):
            val=ast.literal_eval(node.args[0])
            if isinstance(val,bytes): return val
    raise ValueError(f'No static serialized descriptor in {path}')
