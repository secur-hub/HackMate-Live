# Un DNS che risponde dopo due secondi, e conosce soltanto computer.azienda.example. Lo usa prova-nome.sh su Linux.
import socket
import threading

s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
s.bind(('127.0.0.10', 53))


def rispondi(d, chi):
    i, nome = 12, []
    while d[i]:
        nome.append(d[i + 1:i + 1 + d[i]])
        i += 1 + d[i]
    mio = b'.'.join(nome).lower() == b'computer.azienda.example'
    a = mio and d[i + 1:i + 3] == b'\0\1'
    r = d[:2] + (b'\x81\x80' if mio else b'\x81\x83') + b'\0\1' + (b'\0\1' if a else b'\0\0') + b'\0\0\0\0' + d[12:i + 5]
    if a:
        r += b'\xc0\x0c\0\1\0\1\0\0\0\x3c\0\4' + bytes([10, 9, 9, 9])
    threading.Timer(2 if mio else 0, s.sendto, (r, chi)).start()


while True:
    rispondi(*s.recvfrom(2000))
