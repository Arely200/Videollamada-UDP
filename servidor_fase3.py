import socket
import struct
import sys
import time

PUERTO = int(sys.argv[1]) if len(sys.argv) > 1 else 5000
CABECERA = struct.Struct("!IHH")  # id_frame, num_trozo, total_trozos

sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
sock.bind(("0.0.0.0", PUERTO))
sock.settimeout(1.0)
print(f"Servidor fase 3 escuchando en UDP {PUERTO}... (Ctrl+C para salir)")

frames = {}  # id_frame -> {"total": n, "trozos": {num: bytes}}
completos = 0
descartados = 0
ultimo_id = -1
inicio = None  # el reloj arranca con el primer paquete

try:
    while True:
        try:
            datos, origen = sock.recvfrom(65535)
        except socket.timeout:
            continue
        if len(datos) <= CABECERA.size:
            continue
        if inicio is None:
            inicio = time.time()
        id_frame, num, total = CABECERA.unpack(datos[:CABECERA.size])
        f = frames.setdefault(id_frame, {"total": total, "trozos": {}})
        f["trozos"][num] = datos[CABECERA.size:]

        if len(f["trozos"]) == f["total"]:
            jpg = b"".join(f["trozos"][i] for i in range(f["total"]))
            with open("ultimo_frame.jpg", "wb") as out:
                out.write(jpg)
            completos += 1
            ultimo_id = id_frame
            del frames[id_frame]
            # descartar frames viejos incompletos
            for k in [k for k in frames if k < id_frame]:
                del frames[k]
                descartados += 1
            if completos % 30 == 0:
                seg = time.time() - inicio
                print(f"Completos: {completos} | descartados: {descartados} | "
                      f"{completos/seg:.1f} fps | ultimo id {ultimo_id} | de {origen}")
except KeyboardInterrupt:
    print(f"\nFin. Completos: {completos}, descartados: {descartados}")