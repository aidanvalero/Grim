# Puts packetevents' fix for 1.9.3 and 1.9.4 servers into a finished Grim jar: V_1_10 -> V_1_9_3 in the constants of PacketType.class.  python -I patch194.py <in.jar> <out.jar>
import sys, zipfile, struct
a, b = sys.argv[1], sys.argv[2]; n = 0
with zipfile.ZipFile(a) as z, zipfile.ZipFile(b, 'w', zipfile.ZIP_DEFLATED) as o:
    for i in z.infolist():
        d = z.read(i)
        if i.filename.endswith('/packettype/PacketType.class'):
            old, new = b'\x01' + struct.pack('>H', 6) + b'V_1_10', b'\x01' + struct.pack('>H', 7) + b'V_1_9_3'
            print(i.filename, 'V_1_10 constants:', d.count(old), 'V_1_9_3 before:', d.count(new)); assert d.count(old) == 1 and d.count(new) == 0; d = d.replace(old, new); n += 1
        o.writestr(i, d)
assert n == 1
