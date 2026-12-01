import socket
import sys
import cv2
import numpy as np

if len(sys.argv) < 2:
    print("Uso: python cliente_fase2.py IP_SERVIDOR [--prueba]")
    sys.exit(1)

ip = sys.argv[1]
modo_prueba = "--prueba" in sys.argv
PUERTO = 5000

if modo_prueba:
    frame = np.zeros((240, 320, 3), dtype=np.uint8)
    frame[:] = (80, 120, 200)
    cv2.putText(frame, "PRUEBA UDP", (40, 130),
                cv2.FONT_HERSHEY_SIMPLEX, 1, (255, 255, 255), 2)
else:
    cam = cv2.VideoCapture(0)
    ok, frame = cam.read()
    cam.release()
    if not ok:
        print("No se pudo leer la camara")
        sys.exit(1)
    frame = cv2.resize(frame, (320, 240))

ok, buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 50])
datos = buf.tobytes()
print(f"Frame comprimido: {len(datos)} bytes")

if len(datos) > 60000:
    print("Demasiado grande para un datagrama UDP")
    sys.exit(1)

sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
sock.sendto(datos, (ip, PUERTO))
print(f"Enviado a {ip}:{PUERTO}")