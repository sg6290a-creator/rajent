#!/usr/bin/env python3
"""Export BCAPI protobuf field paths to Markdown without executing the vendor modules.

Usage:
  python3 bcapi_schema_export.py /path/to/rajant_api --output BCAPI_schema.md
  python3 bcapi_schema_export.py /path/to/rajant_api --root State --output BCAPI_state.md

Only schema declarations are read; no network connection or credentials are used.
"""
import argparse
import ast
from pathlib import Path

TYPES = {1:'double',2:'float',3:'int64',4:'uint64',5:'int32',6:'fixed64',7:'fixed32',8:'bool',9:'string',10:'group',11:'message',12:'bytes',13:'uint32',14:'enum',15:'sfixed32',16:'sfixed64',17:'sint32',18:'sint64'}
LABELS = {1:'optional',2:'required',3:'repeated'}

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

def first(items, key, default=None):
    return items.get(key, [default])[0]

def string(items, key, default=''):
    value = first(items,key)
    return value.decode('utf-8') if value is not None else default

def descriptor_bytes(path):
    tree = ast.parse(path.read_text(encoding='utf-8'))
    for node in ast.walk(tree):
        if (isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute)
            and node.func.attr == 'AddSerializedFile' and node.args):
            val=ast.literal_eval(node.args[0])
            if isinstance(val,bytes): return val
    raise ValueError(f'No static serialized descriptor in {path}')

def load_schema(directory):
    messages, enums, issues = {}, {}, []
    def register_enum(raw,parent):
        obj=fields(raw); name=parent+'.'+string(obj,1) if parent else string(obj,1)
        enums[name]=[(string(v,1),first(v,2)) for v in map(fields,obj.get(2,[]))]
    def register_message(raw,parent):
        obj=fields(raw); name=parent+'.'+string(obj,1) if parent else string(obj,1)
        messages[name]=[{'name':string(f,1),'number':first(f,3),
                         'label':first(f,4),'type':first(f,5),
                         'target':string(f,6).lstrip('.')} for f in map(fields,obj.get(2,[]))]
        for raw_nested in obj.get(3,[]): register_message(raw_nested,name)
        for raw_enum in obj.get(4,[]): register_enum(raw_enum,name)
    for p in sorted(directory.rglob('*_pb2.py')):
        try:
            f=fields(descriptor_bytes(p)); pkg=string(f,2)
            for msg in f.get(4,[]): register_message(msg,pkg)
            for enum in f.get(5,[]): register_enum(enum,pkg)
        except (ValueError,SyntaxError,OSError) as err: issues.append(str(err))
    return messages,enums,issues

def collect(messages, root, prefix, ancestors=()):
    for f in messages.get(root, []):
        name=f['name']+('[]' if f['label']==3 else '')
        path=f'{prefix}.{name}' if prefix else name
        typ=TYPES.get(f['type'],str(f['type']))
        target=f['target']
        note=''
        if f['type'] in (10,11):
            if target in ancestors or target==root: note='recursive; expansion stopped'
            elif target not in messages: note='unresolved message definition'
        yield (path, typ, LABELS.get(f['label'],str(f['label'])), f['number'], target or '—', note)
        if f['type'] in (10,11) and not note:
            yield from collect(messages,target,path,ancestors+(root,))

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory',type=Path,help='Folder of generated *_pb2.py files')
    parser.add_argument('--root',default='BCMessage',help='Root message type (default BCMessage)')
    parser.add_argument('--output',type=Path,default=Path('BCAPI_schema.md'))
    parser.add_argument('--prefix',default='',help='Optional output path prefix, e.g. state')
    args=parser.parse_args()
    messages,enums,issues=load_schema(args.directory)
    if not messages: parser.error('No descriptors found')
    candidates=[n for n in messages if n==args.root or n.rsplit('.',1)[-1]==args.root]
    if args.root in messages: root=args.root
    elif len(candidates)==1: root=candidates[0]
    else: parser.error(f'Root {args.root!r} is ambiguous or absent: {candidates}')
    rows=list(collect(messages,root,args.prefix))
    lines=['# BCAPI field schema','',
        'Generated from local serialized Protocol Buffers descriptors. Static schema only; not a live-device capture.',
        'Repeated fields use [] (an array index is resolved at runtime). Types describe wire schema, not engineering units.',
        'Presence, units/scaling, firmware support and update rates must be validated on the device.',
        'No field values, credentials, or device configuration are included.',
        '',f'- Root message: `{root}`',f'- Field paths: {len(rows)}',f'- Loaded message types: {len(messages)}',
        '', '## Root fields','',
        '| Name | Type | Cardinality |','|---|---|---|']
    for f in messages[root]:
        lines.append(f"| `{f['name']}` | `{f['target'] or TYPES.get(f['type'])}` | {LABELS.get(f['label'])} |")
    lines+=['','## All field paths','','| Field path | Type | Cardinality | Field no. | Referenced type | Notes |','|---|---|---|---:|---|---|']
    for path,typ,label,num,target,note in rows:
        lines.append(f'| `{path}` | {typ} | {label} | {num} | `{target}` | {note} |')
    if issues: lines+=['','## Parse warnings','']+[f'- {i}' for i in issues]
    args.output.write_text('\n'.join(lines)+'\n',encoding='utf-8')
    print(f'{args.output}: {len(rows)} field paths; {len(issues)} parser warnings')

if __name__=='__main__': main()
