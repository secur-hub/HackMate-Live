#!/usr/bin/env python3
"""Riassunto in numeri di una cattura di QEMU (filter-dump, formato pcap): quanti pacchetti, se macOS ha chiesto e
ottenuto un indirizzo (DHCP), quante domande DNS, quante connessioni TCP e verso quali porte. Nessun contenuto.
   conta-rete.py rete.pcap"""
import collections
import struct
import sys

def main():
    try:
        data = open(sys.argv[1], "rb").read()
    except OSError as e:
        print(f"nessuna cattura: {e}")
        return
    if len(data) < 24:
        print("cattura vuota")
        return
    magic = struct.unpack_from("<I", data)[0]
    end = "<" if magic in (0xA1B2C3D4, 0xA1B23C4D) else ">"
    off, n = 24, 0
    c = collections.Counter()
    tcp_ports = collections.Counter()
    while off + 16 <= len(data):
        _, _, incl, _ = struct.unpack_from(end + "IIII", data, off)
        pkt = data[off + 16: off + 16 + incl]
        off += 16 + incl
        n += 1
        if len(pkt) < 14:
            continue
        etype = struct.unpack_from(">H", pkt, 12)[0]
        if etype == 0x0806:
            c["ARP"] += 1
            continue
        if etype == 0x86DD:
            c["IPv6"] += 1
            continue
        if etype != 0x0800 or len(pkt) < 34:
            c["altro"] += 1
            continue
        ihl = (pkt[14] & 0xF) * 4
        proto = pkt[23]
        l4 = 14 + ihl
        if proto == 17 and len(pkt) >= l4 + 8:
            sp, dp = struct.unpack_from(">HH", pkt, l4)
            if (sp, dp) == (68, 67) and len(pkt) >= l4 + 8 + 240:
                c["DHCP dal Mac"] += 1
            elif (sp, dp) == (67, 68):
                c["DHCP dalla rete (indirizzo dato)"] += 1
            elif dp == 53:
                c["DNS domande"] += 1
            elif sp == 53:
                c["DNS risposte"] += 1
            else:
                c["UDP altro"] += 1
        elif proto == 6 and len(pkt) >= l4 + 14:
            sp, dp = struct.unpack_from(">HH", pkt, l4)
            flags = pkt[l4 + 13]
            if flags & 0x02 and not flags & 0x10:
                c["TCP connessioni aperte dal Mac"] += 1
                tcp_ports[dp] += 1
            else:
                c["TCP altri pacchetti"] += 1
        elif proto == 1:
            c["ICMP"] += 1
        else:
            c["IP altro"] += 1
    print(f"pacchetti: {n}")
    for k, v in sorted(c.items()):
        print(f"  {k}: {v}")
    if tcp_ports:
        print("  porte TCP chiamate: " + ", ".join(f"{p} ({k})" for p, k in tcp_ports.most_common(10)))

main()
