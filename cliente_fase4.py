import socket
import struct
import sys
import threading
import time
import cv2
import numpy as np

if len(sys.argv) < 2:
    print("Uso: python cliente_fase4.py IP_SERVIDOR [--prueba]")
    sys.exit(1)

ip = sys.argv[1]
modo_prueba = "--prueba" in sys.argv
PUERTO = 5000
TROZO = 1200
FPS = 15
CABECERA = struct.Struct("!IHH")  # id_frame, num_trozo, total_trozos
titulo = "Video recibido (PRUEBA)" if modo_prueba else "Video recibido (CAMARA)"

sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
sock.settimeout(0.05)
corriendo = True

cam = None
if not modo_prueba:
    cam = cv2.VideoCapture(0)
    if not cam.isOpened():
        print("No se pudo abrir la camara")
        sys.exit(1)


def enviar():
    id_frame = 0
    while corriendo:
        t0 = time.time()
        if modo_prueba:
            frame = np.zeros((240, 320, 3), dtype=np.uint8)
            frame[:] = (200, 120, 80)
            cv2.putText(frame, "CLIENTE PRUEBA", (20, 110),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.9, (255, 255, 255), 2)
            cv2.putText(frame, f"frame {id_frame}", (20, 160),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.9, (255, 255, 255), 2)
        else:
            ok, frame = cam.read()
            if not ok:
                break
            frame = cv2.resize(frame, (320, 240))

        ok, buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 50])
        datos = buf.tobytes()
        trozos = [datos[i:i + TROZO] for i in range(0, len(datos), TROZO)]
        for num, trozo in enumerate(trozos):
            sock.sendto(CABECERA.pack(id_frame, num, len(trozos)) + trozo, (ip, PUERTO))
        id_frame += 1

        espera = (1.0 / FPS) - (time.time() - t0)
        if espera > 0:
            time.sleep(espera)


hilo = threading.Thread(target=enviar, daemon=True)
hilo.start()
print(f"Conectado a {ip}:{PUERTO}. Pulsa Q en la ventana de video para salir.")

# ventana inicial negra para que waitKey funcione
cv2.imshow(titulo, np.zeros((240, 320, 3), dtype=np.uint8))

frames = {}
ultimo_mostrado = -1
mostrados = 0

while True:
    try:
        datos, _ = sock.recvfrom(65535)
    except socket.timeout:
        datos = None
    except ConnectionResetError:
        datos = None

    if datos and len(datos) > CABECERA.size:
        id_frame, num, total = CABECERA.unpack(datos[:CABECERA.size])
        if id_frame > ultimo_mostrado:
            f = frames.setdefault(id_frame, {"total": total, "trozos": {}})
            f["trozos"][num] = datos[CABECERA.size:]
            if len(f["trozos"]) == f["total"]:
                jpg = b"".join(f["trozos"][i] for i in range(f["total"]))
                img = cv2.imdecode(np.frombuffer(jpg, np.uint8), cv2.IMREAD_COLOR)
                if img is not None:
                    cv2.imshow(titulo, img)
                    mostrados += 1
                ultimo_mostrado = id_frame
                for k in [k for k in frames if k <= id_frame]:
                    del frames[k]

    if cv2.waitKey(1) & 0xFF == ord("q"):
        break

corriendo = False
if cam:
    cam.release()
cv2.destroyAllWindows()
print(f"Fin. Frames mostrados: {mostrados}")