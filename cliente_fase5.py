"""Cliente de videollamada fase 5: interfaz tipo WhatsApp + audio.

Uso: python cliente_fase5.py IP_SERVIDOR [--prueba] [--sin-audio]
Requiere: pip install opencv-python numpy pillow sounddevice
El servidor (servidor_fase4.py) NO cambia: solo reenvia paquetes.

Paquete = 1 byte de tipo + contenido
  tipo 1 (video): CABECERA(id_frame, num_trozo, total_trozos) + trozo de JPEG
  tipo 2 (audio): PCM 16 bits, mono, 16 kHz, bloques de 20 ms
"""
import collections
import socket
import struct
import sys
import threading
import time
import tkinter as tk

import cv2
import numpy as np
from PIL import Image, ImageTk

try:
    import sounddevice as sd
except Exception:  # sin libreria: la llamada sigue, solo sin audio
    sd = None

if len(sys.argv) < 2:
    print("Uso: python cliente_fase5.py IP_SERVIDOR [--prueba] [--sin-audio]")
    sys.exit(1)

IP = sys.argv[1]
PRUEBA = "--prueba" in sys.argv
SIN_AUDIO = "--sin-audio" in sys.argv
PUERTO = 5000
TROZO = 1200
FPS = 15
ANCHO, ALTO = 480, 360
CALIDAD = 60
RATE = 16000
BLOQUE = 320  # 20 ms de audio
T_VIDEO, T_AUDIO = b"\x01", b"\x02"
CABECERA = struct.Struct("!IHH")

# colores estilo WhatsApp oscuro
BG, GRIS, ROJO, VERDE = "#0b141a", "#2a3942", "#e53935", "#00a884"


class Estado:
    corriendo = True
    mic_on = True
    cam_on = True
    local_rgb = None
    remoto_rgb = None
    ultimo_remoto = 0.0
    mostrados = 0
    streams = []
    bufer_audio = collections.deque(maxlen=15)


st = Estado()
sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 1 << 20)
sock.settimeout(0.2)


def frame_texto(texto, color=(40, 40, 40)):
    f = np.full((ALTO, ANCHO, 3), color, np.uint8)
    cv2.putText(f, texto, (40, ALTO // 2), cv2.FONT_HERSHEY_SIMPLEX,
                0.9, (255, 255, 255), 2)
    return f


def enviar_video():
    cam = None
    if not PRUEBA:
        cam = cv2.VideoCapture(0, cv2.CAP_DSHOW)
        if not cam.isOpened():
            print("No se pudo abrir la camara (se envia imagen vacia).")
            cam = None
    id_frame = 0
    while st.corriendo:
        t0 = time.time()
        if not st.cam_on:
            frame = frame_texto("Camara apagada")
        elif PRUEBA:
            frame = frame_texto(f"PRUEBA {id_frame}", (200, 120, 80))
        elif cam is None:
            frame = frame_texto("Sin camara")
        else:
            ok, img = cam.read()
            frame = cv2.resize(img, (ANCHO, ALTO)) if ok else frame_texto("Sin camara")

        # vista previa propia, en espejo como en WhatsApp
        st.local_rgb = cv2.cvtColor(cv2.flip(frame, 1), cv2.COLOR_BGR2RGB)

        ok, buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, CALIDAD])
        datos = buf.tobytes()
        trozos = [datos[i:i + TROZO] for i in range(0, len(datos), TROZO)]
        try:
            for num, t in enumerate(trozos):
                sock.sendto(T_VIDEO + CABECERA.pack(id_frame, num, len(trozos)) + t,
                            (IP, PUERTO))
        except OSError:
            pass
        id_frame += 1

        espera = 1.0 / FPS - (time.time() - t0)
        if espera > 0:
            time.sleep(espera)
    if cam:
        cam.release()


def recibir():
    frames = {}
    ultimo = -1
    while st.corriendo:
        try:
            datos, _ = sock.recvfrom(65535)
        except socket.timeout:
            continue
        except OSError:
            time.sleep(0.01)
            continue
        if len(datos) < 2:
            continue
        tipo, cuerpo = datos[:1], datos[1:]

        if tipo == T_AUDIO:
            st.bufer_audio.append(cuerpo)
        elif tipo == T_VIDEO and len(cuerpo) > CABECERA.size:
            id_frame, num, total = CABECERA.unpack(cuerpo[:CABECERA.size])
            if id_frame <= ultimo:
                continue
            f = frames.setdefault(id_frame, {"total": total, "trozos": {}})
            f["trozos"][num] = cuerpo[CABECERA.size:]
            if len(f["trozos"]) == f["total"]:
                jpg = b"".join(f["trozos"][i] for i in range(f["total"]))
                img = cv2.imdecode(np.frombuffer(jpg, np.uint8), cv2.IMREAD_COLOR)
                if img is not None:
                    st.remoto_rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
                    st.ultimo_remoto = time.time()
                    st.mostrados += 1
                ultimo = id_frame
                for k in [k for k in frames if k <= id_frame]:
                    del frames[k]
            if len(frames) > 30:
                frames.clear()


def iniciar_audio():
    if sd is None or SIN_AUDIO:
        print("Audio desactivado.")
        return

    def entrada(indata, n, tiempo, estado):
        if st.mic_on:
            try:
                sock.sendto(T_AUDIO + indata.tobytes(), (IP, PUERTO))
            except OSError:
                pass

    def salida(outdata, n, tiempo, estado):
        while len(st.bufer_audio) > 8:  # evita acumular retraso
            st.bufer_audio.popleft()
        try:
            chunk = st.bufer_audio.popleft()
        except IndexError:
            outdata.fill(0)
            return
        raw = chunk[:n * 2].ljust(n * 2, b"\0")
        outdata[:] = np.frombuffer(raw, dtype=np.int16).reshape(-1, 1)

    try:
        st.streams = [
            sd.InputStream(samplerate=RATE, channels=1, dtype="int16",
                           blocksize=BLOQUE, callback=entrada),
            sd.OutputStream(samplerate=RATE, channels=1, dtype="int16",
                            blocksize=BLOQUE, callback=salida),
        ]
        for s in st.streams:
            s.start()
        print("Audio activo. Usa audifonos para evitar eco.")
    except Exception as e:
        print(f"Audio no disponible: {e}")
        st.streams = []


def ajustar(rgb, w, h):
    ih, iw = rgb.shape[:2]
    esc = min(w / iw, h / ih)
    return Image.fromarray(rgb).resize(
        (max(1, int(iw * esc)), max(1, int(ih * esc))), Image.BILINEAR)


class Boton(tk.Canvas):
    def __init__(self, padre, texto, color, comando):
        super().__init__(padre, width=64, height=64, bg=BG,
                         highlightthickness=0, cursor="hand2")
        self.ovalo = self.create_oval(4, 4, 60, 60, fill=color, outline="")
        self.txt = self.create_text(32, 32, text=texto, fill="white",
                                    font=("Segoe UI Emoji", 20))
        self.bind("<Button-1>", lambda e: comando())

    def estado(self, texto, color):
        self.itemconfig(self.ovalo, fill=color)
        self.itemconfig(self.txt, text=texto)


class App:
    def __init__(self, root):
        self.root = root
        self.full = False
        self.inicio = time.time()
        root.title("Videollamada")
        root.configure(bg=BG)
        root.geometry("900x680")
        root.minsize(480, 420)

        self.canvas = tk.Canvas(root, bg="black", highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)

        barra = tk.Frame(root, bg=BG)
        barra.pack(fill="x")
        centro = tk.Frame(barra, bg=BG)
        centro.pack(pady=12)
        self.b_mic = Boton(centro, "🎤", GRIS, self.alternar_mic)
        self.b_cam = Boton(centro, "📷", GRIS, self.alternar_cam)
        self.b_full = Boton(centro, "⛶", GRIS, self.pantalla_completa)
        self.b_fin = Boton(centro, "📞", ROJO, self.colgar)
        for b in (self.b_mic, self.b_cam, self.b_full, self.b_fin):
            b.pack(side="left", padx=10)

        root.bind("<F11>", lambda e: self.pantalla_completa())
        root.bind("<Escape>", lambda e: self.pantalla_completa() if self.full else None)
        root.bind("<q>", lambda e: self.colgar())
        root.protocol("WM_DELETE_WINDOW", self.colgar)
        self.actualizar()

    def alternar_mic(self):
        st.mic_on = not st.mic_on
        self.b_mic.estado("🎤" if st.mic_on else "🔇", GRIS if st.mic_on else ROJO)

    def alternar_cam(self):
        st.cam_on = not st.cam_on
        self.b_cam.estado("📷" if st.cam_on else "🚫", GRIS if st.cam_on else ROJO)

    def pantalla_completa(self):
        self.full = not self.full
        self.root.attributes("-fullscreen", self.full)

    def colgar(self):
        st.corriendo = False
        for s in st.streams:
            try:
                s.stop()
                s.close()
            except Exception:
                pass
        self.root.destroy()

    def actualizar(self):
        if not st.corriendo:
            return
        c = self.canvas
        w, h = c.winfo_width(), c.winfo_height()
        if w > 10 and h > 10:
            c.delete("all")
            ahora = time.time()
            if st.remoto_rgb is not None and ahora - st.ultimo_remoto < 3:
                self.foto_remota = ImageTk.PhotoImage(ajustar(st.remoto_rgb, w, h))
                c.create_image(w // 2, h // 2, image=self.foto_remota)
            else:
                c.create_text(w // 2, h // 2, text="Esperando al otro participante...",
                              fill="#8696a0", font=("Segoe UI", 16))
            if st.local_rgb is not None:
                pw = max(120, min(w // 4, 240))
                ph = pw * 3 // 4
                self.foto_local = ImageTk.PhotoImage(
                    Image.fromarray(st.local_rgb).resize((pw, ph), Image.BILINEAR))
                x, y = w - pw - 16, 16
                c.create_rectangle(x - 2, y - 2, x + pw + 2, y + ph + 2,
                                   outline=VERDE, width=2)
                c.create_image(x, y, image=self.foto_local, anchor="nw")
            s = int(ahora - self.inicio)
            c.create_text(16, 16, anchor="nw", text=f"{s // 60:02d}:{s % 60:02d}",
                          fill="white", font=("Segoe UI", 14, "bold"))
        self.root.after(40, self.actualizar)


root = tk.Tk()
app = App(root)
hilos = [threading.Thread(target=enviar_video, daemon=True),
         threading.Thread(target=recibir, daemon=True)]
for h in hilos:
    h.start()
iniciar_audio()
print(f"Conectado a {IP}:{PUERTO}. Cierra la ventana o pulsa Q para salir.")
root.mainloop()
st.corriendo = False
for h in hilos:
    h.join(timeout=1)
print(f"Fin. Frames mostrados: {st.mostrados}")
