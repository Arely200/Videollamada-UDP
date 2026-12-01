git init
git add .
git commit -m "Lumen: versión inicial"
git branch -M main
git remote add origin https://github.com/Arely200/Lumen-Videollamada.git
git push -u origin mainimport socket
import struct
import sys
import time
import cv2
import numpy as np

if len(sys.argv) < 2:
    print("Uso: python cliente_fase3.py IP_SERVIDOR [--prueba] [--segundos N]")
    sys.exit(1)

ip = sys.argv[1]
modo_prueba = "--prueba" in sys.argv
segundos = 10
if "--segundos" in sys.argv:
    segundos = int(sys.argv[sys.argv.index("--segundos") + 1])

PUERTO = 5000
TROZO = 1200
FPS = 15
CABECERA = struct.Struct("!IHH")  # id_frame, num_trozo, total_trozos

cam = None
if not modo_prueba:
    cam = cv2.VideoCapture(0)
    if not cam.isOpened():
        print("No se pudo abrir la camara")
        sys.exit(1)

sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
id_frame = 0
paquetes = 0
bytes_total = 0
inicio = time.time()
print(f"Enviando a {ip}:{PUERTO} durante {segundos} segundos...")

while time.time() - inicio < segundos:
    t0 = time.time()

    if modo_prueba:
        frame = np.zeros((240, 320, 3), dtype=np.uint8)
        frame[:] = (80, 120, 200)
        cv2.putText(frame, f"FRAME {id_frame}", (40, 130),
                    cv2.FONT_HERSHEY_SIMPLEX, 1, (255, 255, 255), 2)
    else:
        ok, frame = cam.read()
        if not ok:
            print("No se pudo leer la camara")
            break
        frame = cv2.resize(frame, (320, 240))

    ok, buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 50])
    datos = buf.tobytes()

    trozos = [datos[i:i + TROZO] for i in range(0, len(datos), TROZO)]
    total = len(trozos)
    for num, trozo in enumerate(trozos):
        sock.sendto(CABECERA.pack(id_frame, num, total) + trozo, (ip, PUERTO))
        paquetes += 1
        bytes_total += len(trozo) + CABECERA.size

    id_frame += 1
    espera = (1.0 / FPS) - (time.time() - t0)
    if espera > 0:
        time.sleep(espera)

if cam:
    cam.release()
print(f"Fin. Frames: {id_frame} | paquetes: {paquetes} | bytes: {bytes_total}")