# Third party plugins for the cases that need one (cases.PLUGINS), put into the staged server before run.sh copies it.
# Each jar is pinned by release and sha256 and is only fetched when a named case asks for it, so every other run keeps
# the server it had.
#   python3 rig/stage/fuzz/plugins.py <cases, comma-separated> <the server's plugins dir>
import hashlib, io, os, sys, urllib.request, zipfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cases

names = [c.strip() for c in sys.argv[1].split(',') if c.strip()]
dest = sys.argv[2]
for key in cases.plugins(names):
    spec = cases.PLUGINS[key]
    req = urllib.request.Request(spec['url'], headers={'User-Agent': 'mod-compat-check/1.0'})
    data = urllib.request.urlopen(req, timeout=120).read()
    got = hashlib.sha256(data).hexdigest()
    if got != spec['sha256']:
        raise SystemExit(f'{spec["jar"]}: sha256 {got}, pinned {spec["sha256"]}')
    with open(os.path.join(dest, spec['jar']), 'wb') as f:
        f.write(data)
    note = ''
    if 'config' in spec:
        inside, out, edits = spec['config']
        text = zipfile.ZipFile(io.BytesIO(data)).read(inside).decode('utf-8')
        for old, new in edits:
            if text.count(old) != 1:
                raise SystemExit(f'{spec["jar"]} {inside}: "{old}" is there {text.count(old)} times, not once')
            text = text.replace(old, new)
        path = os.path.join(dest, out)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'w', encoding='utf-8', newline='\n') as f:
            f.write(text)
        note = f', {out} with {len(edits)} edits'
    print(f'plugin {spec["jar"]} ({len(data)} bytes, sha256 ok){note}')
