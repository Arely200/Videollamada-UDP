import socket

PUERTO = 5000
sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
sock.bind(("0.0.0.0", PUERTO))
print(f"Servidor escuchando en UDP {PUERTO}...")

datos, origen = sock.recvfrom(65535)
print(f"Recibidos {len(datos)} bytes de {origen}")

with open("frame_recibido.jpg", "wb") as f:
    f.write(datos)
print("Guardado: frame_recibido.jpg")