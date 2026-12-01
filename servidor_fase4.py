import socket
import sys
import time

PUERTO = int(sys.argv[1]) if len(sys.argv) > 1 else 5000

sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
sock.bind(("0.0.0.0", PUERTO))
sock.settimeout(1.0)
print(f"Servidor fase 4 escuchando en UDP {PUERTO}... (Ctrl+C para salir)")

clientes = {}   # direccion (ip, puerto) -> hora del ultimo paquete
reenviados = 0
recibidos = 0
TIEMPO_INACTIVO = 10  # segundos sin paquetes = el cliente se fue
ultimo_aviso = time.time()

try:
    while True:
        try:
            datos, origen = sock.recvfrom(65535)
        except socket.timeout:
            datos = None

        ahora = time.time()

        if datos:
            if origen not in clientes:
                print(f"Cliente nuevo: {origen}")
            clientes[origen] = ahora
            recibidos += 1

            # reenviar a todos los demas clientes
            for destino in clientes:
                if destino != origen:
                    sock.sendto(datos, destino)
                    reenviados += 1

        # quitar clientes inactivos
        for c in [c for c, t in clientes.items() if ahora - t > TIEMPO_INACTIVO]:
            print(f"Cliente desconectado: {c}")
            del clientes[c]

        if ahora - ultimo_aviso >= 5:
            print(f"Clientes: {len(clientes)} | recibidos: {recibidos} | reenviados: {reenviados}")
            ultimo_aviso = ahora
except KeyboardInterrupt:
    print(f"\nFin. Recibidos: {recibidos}, reenviados: {reenviados}")