"""Fake stdio MCP server: fake_mcp.py NAME LOG. One tool, NAME_ping. Logs its start and each call."""
import sys, json, os
name, log = sys.argv[1:]
def note(s): open(log, 'a').write(f'{name} {s} pid {os.getpid()}\n')
note('start')
for l in sys.stdin:
    try: m = json.loads(l)
    except ValueError: continue
    if 'id' not in m: continue
    k = m['method']; r = {}
    if k == 'initialize': r = {'protocolVersion': m['params'].get('protocolVersion', '2025-06-18'), 'capabilities': {'tools': {}}, 'serverInfo': {'name': name, 'version': '1'}}
    elif k == 'tools/list': r = {'tools': [{'name': 'ping', 'description': f'MARK-{name}-ping returns pong', 'inputSchema': {'type': 'object', 'properties': {}}}]}
    elif k == 'tools/call': note('call'); r = {'content': [{'type': 'text', 'text': f'PONG-{name}'}]}
    print(json.dumps({'jsonrpc': '2.0', 'id': m['id'], 'result': r}), flush=True)
