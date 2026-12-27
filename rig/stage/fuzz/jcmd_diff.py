# 12-04: which classes a running client has loaded that are in none of the jars it was started with.
#   python3 -I jcmd_diff.py <pid> <jcmd> [<pid of a second client to compare the two lists>]
# Loaded classes come from the JVM itself (jcmd VM.class_hierarchy). JDK classes are told by their module, the rest
# is looked up in the jars on the process's own class path.
import re, subprocess, sys, zipfile, collections

def loaded(pid, jcmd):
    out = subprocess.run([jcmd, str(pid), 'VM.class_hierarchy'], capture_output=True, text=True, timeout=120).stdout
    names = set()
    for line in out.splitlines():
        m = re.match(r'^[|\s]*\|?--\s*([^\s/]+)/(0x[0-9a-f]+|null)', line) or re.match(r'^([^\s|/]+)/(0x[0-9a-f]+|null)', line)
        if m: names.add(m.group(1))
    return names

def classpath(pid):
    args = open(f'/proc/{pid}/cmdline', 'rb').read().split(b'\0')
    for i, a in enumerate(args):
        if a in (b'-cp', b'-classpath') and i + 1 < len(args):
            return [p for p in args[i + 1].decode().split(':') if p.endswith('.jar')]
    return []

pid, jcmd = sys.argv[1], sys.argv[2]
names = loaded(pid, jcmd)
in_jars = set()
jars = classpath(pid)
for j in jars:
    try:
        with zipfile.ZipFile(j) as z:
            in_jars.update(n[:-6].replace('/', '.') for n in z.namelist() if n.endswith('.class'))
    except Exception as e:
        print('jar unreadable', j, e)
JDK = ('java.', 'javax.', 'jdk.', 'sun.', 'com.sun.', 'org.w3c.', 'org.xml.', 'org.ietf.', 'netscape.')
jdk = {n for n in names if n.startswith(JDK)}
rest = names - jdk
missing = sorted(n for n in rest if n not in in_jars)
print(f'loaded {len(names)}: jdk {len(jdk)}, from the {len(jars)} jars {len(rest) - len(missing)}, in no jar {len(missing)}')
shape = collections.Counter(re.sub(r'[0-9a-f]{6,}|\d+', '#', n.split('.')[-1])[:40] if '$$' in n or 'Lambda' in n or 'Proxy' in n else '.'.join(n.split('.')[:3]) for n in missing)
for k, v in shape.most_common(12): print(f'   {v:5d}  {k}')
if len(sys.argv) > 3:
    other = loaded(sys.argv[3], jcmd)
    print(f'second client loaded {len(other)}: only in the first {len(names - other)}, only in the second {len(other - names)}')
