#!/usr/bin/env python3
"""Read-only probe for the legacy rajant-api 0.1.1 IPv4 client, or import collect_present().

This is a compatibility-test utility, NOT the low-latency streaming implementation.
Never writes device config; output consists only of received field names and types.
The legacy client uses IPv4 and old ssl.wrap_socket (try Python 3.11).
"""
import argparse
import getpass
from pathlib import Path
from time import monotonic, sleep

def collect_present(message, prefix='state', output=None):
    """Enumerate fields present in a decoded protobuf message; omit all scalar values."""
    if output is None:
        output={}
    for fd,val in message.ListFields():
        repeated = fd.label == fd.LABEL_REPEATED if not hasattr(fd,'is_repeated') else fd.is_repeated
        path = f'{prefix}.{fd.name}' + ('[]' if repeated else '')
        typ = fd.message_type.full_name if fd.message_type else fd.enum_type.full_name if fd.enum_type else str(fd.type)
        output[path]=(typ, 'repeated' if repeated else 'singular')
        if fd.message_type:
            if repeated:
                for item in val:
                    collect_present(item,path,output)
            else:
                collect_present(val,path,output)
    return output

def write_markdown(output, filename, samples, timings):
    lines=['# BCAPI fields actually present (legacy schema decoder)','',
           f'- Successful samples: {samples}',f'- Distinct paths: {len(output)}',
           '- Values are intentionally omitted. Unknown fields outside the decoder schema are not listed.',
           '- Timings below include the legacy ping/request/response method; they are not the source update frequency.',
           '','| Path | Protobuf type (scalar type ID or referenced type) | Cardinality |','|---|---|---|']
    lines.extend(f'| `{key}` | `{typ}` | {card} |' for key,(typ,card) in sorted(output.items()))
    if timings: lines.extend(['','Request time (s): '+', '.join(f'{t:.4f}' for t in timings)])
    Path(filename).write_text('\n'.join(lines)+'\n',encoding='utf-8')

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--host',required=True,help='Reachable IPv4 address of your authorized device')
    p.add_argument('--port',type=int,default=2300)
    p.add_argument('--samples',type=int,default=5)
    p.add_argument('--interval',type=float,default=1.0)
    p.add_argument('--output',default='BCAPI_live_fields.md')
    args=p.parse_args()
    if args.samples<1 or args.interval<0: p.error('samples >= 1 and interval >= 0 required')
    from ipaddress import IPv4Address
    try: IPv4Address(args.host)
    except ValueError: p.error('The legacy client is IPv4-only. A reachable IPv4 address is required.')
    try: from rajant_api import Breadcrumb
    except ImportError as e: p.error(f'Legacy rajant-api import failed: {e}. See Python version/dependencies.')
    password=getpass.getpass('Rajant VIEW role password: ')
    bc=Breadcrumb(host=args.host,port=args.port,role='VIEW',password=password)
    fields={};times=[];ok=0
    try:
        if not bc.authenticate():
            raise SystemExit('Authentication failed; no output created. Check IPv4, VIEW credentials, TLS compatibility.')
        for idx in range(args.samples):
            t=monotonic()
            state=bc.get_state()
            if state is not False and hasattr(state,'ListFields'):
                collect_present(state,output=fields);times.append(monotonic()-t);ok+=1
                print(f'Sample {idx+1}: {len(fields)} distinct paths')
            else:
                print(f'Sample {idx+1}: request failed')
            if idx+1<args.samples: sleep(args.interval)
    finally:
        if bc.connection is not None: bc.connection.close()
    if not ok: raise SystemExit('No successful responses, no output created.')
    write_markdown(fields,args.output,ok,times)
    print(f'Saved {args.output}')
if __name__=='__main__': main()
