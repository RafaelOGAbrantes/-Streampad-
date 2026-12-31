#!/usr/bin/env python3
# Streampad - transforma um iPad antigo em painel de atalhos e segunda tela do computador.
# Funciona no Windows usando so a biblioteca padrao do Python.
# Aceita apenas a rede local e exige o codigo de acesso.
import base64
import ctypes
import hashlib
import hmac
import ipaddress
import json
import os
import re
import secrets
import shutil
import socket
import subprocess
import sys
import threading
import time
from ctypes import wintypes
from http.server import BaseHTTPRequestHandler, HTTPServer
from socketserver import ThreadingMixIn
from urllib.parse import parse_qs, quote, urlparse

NOWIN = 0x08000000  # nao abrir janela de console no Windows

BASE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(BASE, "icones")
CONFIG_PATH = os.path.join(BASE, "config.json")
WALLPAPER = os.path.join(BASE, "wallpaper.jpg")
SHORTCUT_DIR = os.path.join(BASE, "Atalhos")
NOTE_PATH = os.path.join(BASE, "nota.txt")
MAX_FAVS = 6
PHOTO_DIR = os.path.join(BASE, "Fotos")
FITS = ("contain", "cover", "fill")
HOMES = ("grid", "screen")
WALLS = ("none", "g1", "g2", "g3", "g4", "photo")
SIZES = ("s", "m", "l")
ACCENTS = ("#2f6fed", "#0d9488", "#c2410c", "#7c3aed", "#be185d", "#4d7c0f")
QUALITY = {"fast": (960, 40), "balanced": (1280, 50), "sharp": (1600, 65)}

WIN_SKIP = ("uninstall", "desinstal", "readme", "leia-me", "help", "ajuda", "website",
            "documentation", "license", "release notes")

ACTION_IDS = ("vol_down", "vol_up", "mute", "mission", "display_off", "play_pause", "next_track", "prev_track")
WIN_KEYS = {"enter": 0x0D, "backspace": 0x08, "tab": 0x09, "esc": 0x1B, "space": 0x20,
            "left": 0x25, "up": 0x26, "right": 0x27, "down": 0x28}

# Windows APIs
user32 = ctypes.windll.user32
gdi32 = ctypes.windll.gdi32
shell32 = ctypes.windll.shell32
ole32 = ctypes.windll.ole32
gdiplus = ctypes.windll.gdiplus
kernel32 = ctypes.windll.kernel32

try:
    user32.SetProcessDPIAware()
except Exception:
    pass

# Inicializa GDI+
class GdiplusStartupInput(ctypes.Structure):
    _fields_ = [
        ("GdiplusVersion", ctypes.c_uint32),
        ("DebugEventCallback", ctypes.c_void_p),
        ("SuppressBackgroundThread", ctypes.c_bool),
        ("SuppressExternalCodecs", ctypes.c_bool),
    ]

_gdi_token = ctypes.c_ulong()
_gdi_si = GdiplusStartupInput(1, None, False, False)
gdiplus.GdiplusStartup(ctypes.byref(_gdi_token), ctypes.byref(_gdi_si), None)

# Obtem CLSID dos encoders JPEG e PNG
class ImageCodecInfo(ctypes.Structure):
    _fields_ = [
        ("Clsid", ctypes.c_byte * 16),
        ("FormatID", ctypes.c_byte * 16),
        ("CodecName", ctypes.c_wchar_p),
        ("DllName", ctypes.c_wchar_p),
        ("FormatDescription", ctypes.c_wchar_p),
        ("FilenameExtension", ctypes.c_wchar_p),
        ("MimeType", ctypes.c_wchar_p),
        ("Flags", ctypes.c_uint32),
        ("Version", ctypes.c_uint32),
        ("SigCount", ctypes.c_uint32),
        ("SigSize", ctypes.c_uint32),
        ("SigPattern", ctypes.c_void_p),
        ("SigMask", ctypes.c_void_p),
    ]

_num_codecs = ctypes.c_uint32()
_codecs_size = ctypes.c_uint32()
gdiplus.GdipGetImageEncodersSize(ctypes.byref(_num_codecs), ctypes.byref(_codecs_size))
_codecs_buf = (ctypes.c_byte * _codecs_size.value)()
gdiplus.GdipGetImageEncoders(_num_codecs.value, _codecs_size.value, _codecs_buf)

JPEG_CLSID = None
PNG_CLSID = None
_offset = 0
for _ in range(_num_codecs.value):
    _codec = ImageCodecInfo.from_buffer(_codecs_buf, _offset)
    if _codec.MimeType == "image/jpeg":
        JPEG_CLSID = (ctypes.c_byte * 16).from_buffer_copy(_codec.Clsid)
    elif _codec.MimeType == "image/png":
        PNG_CLSID = (ctypes.c_byte * 16).from_buffer_copy(_codec.Clsid)
    _offset += ctypes.sizeof(ImageCodecInfo)

# Estruturas para parametros de compressao JPEG
class EncoderParameter(ctypes.Structure):
    _fields_ = [
        ("Guid", ctypes.c_byte * 16),
        ("NumberOfValues", ctypes.c_ulong),
        ("Type", ctypes.c_ulong),
        ("Value", ctypes.c_void_p),
    ]

class EncoderParameters(ctypes.Structure):
    _fields_ = [
        ("Count", ctypes.c_uint),
        ("Parameter", EncoderParameter * 1),
    ]

QUALITY_GUID = (ctypes.c_byte * 16)(0xb5, 0xe4, 0x5b, 0x1d, 0x4a, 0xfa, 0x2d, 0x45, 0x9c, 0xdd, 0x5d, 0xb3, 0x51, 0x05, 0xe7, 0xeb)
IID_IShellItemImageFactory = (ctypes.c_byte * 16)(0x79, 0x8b, 0xc1, 0xbc, 0x16, 0xba, 0x2f, 0x44, 0x80, 0xc4, 0x8a, 0x59, 0xc3, 0x0c, 0x46, 0x3b)

class SIZE(ctypes.Structure):
    _fields_ = [("cx", ctypes.c_long), ("cy", ctypes.c_long)]

class SHFILEINFOW(ctypes.Structure):
    _fields_ = [
        ("hIcon", wintypes.HICON),
        ("iIcon", ctypes.c_int),
        ("dwAttributes", wintypes.DWORD),
        ("szDisplayName", ctypes.c_wchar * 260),
        ("szTypeName", ctypes.c_wchar * 80),
    ]

_gdi_lock = threading.Lock()


def clean_favorites(items):
    """Valida a lista de favoritos; aceita o formato antigo (so nomes de apps)."""
    out = []
    for it in (items or []):
        if len(out) >= MAX_FAVS:
            break
        if isinstance(it, str):
            it = {"kind": "app", "name": it}
        if not isinstance(it, dict):
            continue
        kind = it.get("kind")
        name = str(it.get("name", "")).strip()[:60]
        if not name:
            continue
        if kind in ("app", "shortcut"):
            out.append({"kind": kind, "name": name})
        elif kind == "url":
            url = str(it.get("url", "")).strip()[:500]
            if url.lower().startswith(("http://", "https://")) and " " not in url:
                out.append({"kind": "url", "name": name, "url": url,
                            "where": "ipad" if it.get("where") == "ipad" else "pc"})
    return out


def clean_settings(raw):
    wall = raw.get("wallpaper") if raw.get("wallpaper") in WALLS else "none"
    if wall == "photo" and not os.path.exists(WALLPAPER):
        wall = "none"
    try:
        display = int(raw.get("display", 1))
    except (TypeError, ValueError):
        display = 1
    return {
        "favorites": clean_favorites(raw.get("favorites")),
        "size": raw.get("size") if raw.get("size") in SIZES else "m",
        "accent": raw.get("accent") if raw.get("accent") in ACCENTS else ACCENTS[0],
        "quality": raw.get("quality") if raw.get("quality") in QUALITY else "balanced",
        "home": raw.get("home") if raw.get("home") in HOMES else "grid",
        "wallpaper": wall,
        "fit": raw.get("fit") if raw.get("fit") in FITS else "contain",
        "display": display if 1 <= display <= 6 else 1,
        "city": str(raw.get("city") or "").strip()[:60],
        "remote": raw.get("remote") is True,
    }


if not os.path.exists(CONFIG_PATH):
    alphabet = "abcdefghjkmnpqrstuvwxyz23456789"
    token = "".join(secrets.choice(alphabet) for _ in range(6))
    _default_config = {"port": 8787, "token": token, "favorites": []}
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(_default_config, f, indent=2)

with open(CONFIG_PATH, encoding="utf-8") as f:
    _raw = json.load(f)
PORT = int(_raw.get("port", 8787))
TOKEN = str(_raw["token"])
REMOTE_TOKEN = str(_raw.get("remote_token") or "")
SETTINGS = clean_settings(_raw)
_settings_lock = threading.Lock()


def save_settings(new, allow_remote=True):
    """Grava as configuracoes. O acesso remoto so pode ser ligado ou desligado pela rede local."""
    global SETTINGS, REMOTE_TOKEN
    with _settings_lock:
        cleaned = clean_settings(new)
        if not allow_remote:
            cleaned["remote"] = SETTINGS["remote"]
        if cleaned["remote"] and not REMOTE_TOKEN:
            alphabet = "abcdefghjkmnpqrstuvwxyz23456789"
            REMOTE_TOKEN = "".join(secrets.choice(alphabet) for _ in range(24))
        SETTINGS = cleaned
        data = {"port": PORT, "token": TOKEN, "remote_token": REMOTE_TOKEN}
        data.update(SETTINGS)
        tmp = CONFIG_PATH + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        os.chmod(tmp, 0o600)
        os.replace(tmp, CONFIG_PATH)
    TUNNEL.sync()
    return SETTINGS


class Tunnel:
    """Acesso remoto: abre um tunel HTTPS com o cloudflared (se estiver instalado)."""

    def __init__(self):
        self.proc = None
        self.url = ""
        self.lock = threading.Lock()

    def binary(self):
        found = shutil.which("cloudflared")
        if found:
            return found
        return ""

    def running(self):
        return self.proc is not None and self.proc.poll() is None

    def sync(self):
        with self.lock:
            want = SETTINGS["remote"]
            if want and not self.running():
                binary = self.binary()
                if not binary:
                    return
                self.url = ""
                try:
                    self.proc = subprocess.Popen(
                        [binary, "tunnel", "--url", "http://localhost:%d" % PORT, "--no-autoupdate"],
                        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                        creationflags=NOWIN)
                except Exception:
                    self.proc = None
                    return
                threading.Thread(target=self.watch, args=(self.proc,), daemon=True).start()
            elif not want:
                self.stop()

    def stop(self):
        if self.running():
            try:
                self.proc.terminate()
            except Exception:
                pass
        self.proc = None
        self.url = ""

    def watch(self, proc):
        try:
            for raw in proc.stderr:
                m = re.search(rb"https://[a-z0-9-]+\.trycloudflare\.com", raw)
                if m and proc is self.proc:
                    self.url = m.group(0).decode("ascii")
        except Exception:
            pass

    def status(self):
        return {"enabled": SETTINGS["remote"], "installed": bool(self.binary()),
                "url": self.url if self.running() else "", "token": REMOTE_TOKEN}


TUNNEL = Tunnel()


def is_remote(handler):
    """Pedidos que chegam pelo tunel trazem cabecalhos de proxy; os da rede local, nao."""
    return any(handler.headers.get(h) for h in
               ("Cf-Connecting-Ip", "Cf-Ray", "X-Forwarded-For", "X-Forwarded-Host", "Forwarded"))


_cache = {"apps": (0, {}), "shortcuts": (0, [])}


def app_id(path):
    return hashlib.md5(path.encode("utf-8")).hexdigest()[:12]


def win_scan():
    """Apps do Menu Iniciar (inclui os da Microsoft Store e atalhos .lnk)."""
    found = {}
    # 1. Varre os atalhos .lnk reais primeiro (traz caminhos exatos)
    roots = [os.path.join(os.environ.get("APPDATA", ""), "Microsoft", "Windows", "Start Menu", "Programs"),
             os.path.join(os.environ.get("PROGRAMDATA", ""), "Microsoft", "Windows", "Start Menu", "Programs")]
    for root in roots:
        for dirpath, _dirs, files in os.walk(root):
            for fname in files:
                if fname.lower().endswith(".lnk"):
                    name = fname[:-4]
                    if any(w in name.lower() for w in WIN_SKIP):
                        continue
                    path = os.path.join(dirpath, fname)
                    found.setdefault(app_id(path), (name, "lnk:" + path))

    # 2. Varre tambem apps modernos/UWP do Windows via Get-StartApps
    try:
        cmd = ("[Console]::OutputEncoding=[Text.Encoding]::UTF8; "
               "Get-StartApps | ForEach-Object { $_.Name + '|' + $_.AppID }")
        out = subprocess.run(["powershell", "-NoProfile", "-Command", cmd],
                             capture_output=True, timeout=15, creationflags=NOWIN)
        for line in out.stdout.decode("utf-8", "ignore").splitlines():
            name, _sep, appid = line.strip().rpartition("|")
            if not name or not appid or any(w in name.lower() for w in WIN_SKIP):
                continue
            aid = app_id(appid)
            if aid not in found:
                found[aid] = (name, "app:" + appid)
    except Exception:
        pass

    return found


def scan_apps():
    """Devolve {id: (nome, alvo)} dos apps instalados, com cache."""
    stamp, data = _cache["apps"]
    if data and time.time() - stamp < 300:
        return data
    found = win_scan()
    _cache["apps"] = (time.time(), found)
    return found


def open_app(target):
    if target.startswith("lnk:"):
        os.startfile(target[4:])
    elif target.startswith("app:"):
        subprocess.Popen(["explorer.exe", "shell:AppsFolder\\" + target[4:]], creationflags=NOWIN)
    else:
        os.startfile(target)
    return True


def open_url(url):
    os.startfile(url)
    return True


def win_shortcut_files():
    try:
        return {os.path.splitext(f)[0]: os.path.join(SHORTCUT_DIR, f)
                for f in os.listdir(SHORTCUT_DIR)
                if not f.startswith(".") and os.path.isfile(os.path.join(SHORTCUT_DIR, f))}
    except OSError:
        return {}


def list_shortcuts():
    """Arquivos da pasta Atalhos do Streampad."""
    stamp, data = _cache["shortcuts"]
    if time.time() - stamp < 10:
        return data
    names = sorted(win_shortcut_files(), key=str.lower)
    _cache["shortcuts"] = (time.time(), names)
    return names


def run_shortcut(name):
    path = win_shortcut_files().get(name)
    if path:
        os.startfile(path)
        return True
    return False


def win_key(vk, down=True, up=True):
    if down:
        user32.keybd_event(vk, 0, 0, 0)
    if up:
        user32.keybd_event(vk, 0, 2, 0)


def run_action(action):
    if action == "vol_down":
        for _ in range(5):
            win_key(0xAE)
    elif action == "vol_up":
        for _ in range(5):
            win_key(0xAF)
    elif action == "mute":
        win_key(0xAD)
    elif action == "play_pause":
        win_key(0xB3)
    elif action == "next_track":
        win_key(0xB0)
    elif action == "prev_track":
        win_key(0xB1)
    elif action == "mission":
        win_key(0x5B, up=False)
        win_key(0x09)
        win_key(0x5B, down=False)
    elif action == "display_off":
        user32.PostMessageW(0xFFFF, 0x0112, 0xF170, 2)
    return True


def find_app(apps, wanted):
    key = wanted.lower()
    by_lower = {}
    for aid, (name, _p) in apps.items():
        by_lower.setdefault(name.lower(), aid)
    if key in by_lower:
        return by_lower[key]
    for low, cand in sorted(by_lower.items(), key=lambda kv: len(kv[0])):
        if key in low:
            return cand
    return ""


def resolve_favorites(apps):
    shortcuts = win_shortcut_files()
    result = []
    for fav in SETTINGS["favorites"]:
        item = dict(fav)
        if fav["kind"] == "app":
            aid = find_app(apps, fav["name"])
            item["id"] = aid
            if aid:
                item["name"] = apps[aid][0]
            else:
                item["missing"] = True
        elif fav["kind"] == "shortcut":
            if fav["name"] not in shortcuts:
                item["missing"] = True
            else:
                item["id"] = "sc_" + app_id(fav["name"])
        result.append(item)
    return result


# ---------- Extracao nativa de icones no Windows (GDI+ & Shell) ----------
def extract_icon_to_file(target, out_png):
    """Extrai o icone original do Windows em alta resolucao e salva como PNG."""
    try:
        ole32.CoInitialize(None)
    except Exception:
        pass

    parsing_name = target
    if target.startswith("app:"):
        parsing_name = "shell:AppsFolder\\" + target[4:]
    elif target.startswith("lnk:"):
        parsing_name = target[4:]

    with _gdi_lock:
        # Metodo 1: IShellItemImageFactory (qualidade nativa com canal Alpha)
        pItem = ctypes.c_void_p()
        hr = shell32.SHCreateItemFromParsingName(parsing_name, None, IID_IShellItemImageFactory, ctypes.byref(pItem))
        if hr == 0 and pItem:
            try:
                vtbl_ptr = ctypes.cast(pItem, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
                GetImage = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, SIZE, ctypes.c_int, ctypes.POINTER(wintypes.HBITMAP))(vtbl_ptr[3])
                Release = ctypes.WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)(vtbl_ptr[2])
                hBitmap = wintypes.HBITMAP()
                hr_img = GetImage(pItem, SIZE(128, 128), 0x0, ctypes.byref(hBitmap))
                Release(pItem)
                if hr_img == 0 and hBitmap:
                    pBitmap = ctypes.c_void_p()
                    st = gdiplus.GdipCreateBitmapFromHBITMAP(hBitmap, None, ctypes.byref(pBitmap))
                    gdi32.DeleteObject(hBitmap)
                    if st == 0 and pBitmap:
                        gdiplus.GdipSaveImageToFile(pBitmap, out_png, PNG_CLSID, None)
                        gdiplus.GdipDisposeImage(pBitmap)
                        if os.path.exists(out_png) and os.path.getsize(out_png) > 100:
                            return True
            except Exception:
                pass

        # Metodo 2: SHGetFileInfoW fallback (para atalhos ou arquivos convencionais)
        file_path = target
        if target.startswith("lnk:"):
            file_path = target[4:]
        elif target.startswith("app:"):
            part = target[4:]
            if "\\" in part:
                file_path = part

        try:
            sfi = SHFILEINFOW()
            # SHGFI_ICON (0x100) | SHGFI_LARGEICON (0x0)
            res = shell32.SHGetFileInfoW(file_path, 0, ctypes.byref(sfi), ctypes.sizeof(sfi), 0x100)
            if res and sfi.hIcon:
                pBitmap = ctypes.c_void_p()
                st = gdiplus.GdipCreateBitmapFromHICON(sfi.hIcon, ctypes.byref(pBitmap))
                user32.DestroyIcon(sfi.hIcon)
                if st == 0 and pBitmap:
                    gdiplus.GdipSaveImageToFile(pBitmap, out_png, PNG_CLSID, None)
                    gdiplus.GdipDisposeImage(pBitmap)
                    if os.path.exists(out_png) and os.path.getsize(out_png) > 100:
                        return True
        except Exception:
            pass

    return False


def get_icon_png_by_id(aid):
    """Devolve o caminho do PNG do icone em cache ou None."""
    os.makedirs(CACHE, exist_ok=True)
    out_png = os.path.join(CACHE, "ico_" + aid + ".png")
    if os.path.exists(out_png):
        return out_png

    # 1. Verifica se e atalho da pasta Atalhos
    shortcuts = win_shortcut_files()
    if aid.startswith("sc_"):
        target_hash = aid[3:]
        for name, path in shortcuts.items():
            if app_id(name) == target_hash:
                if extract_icon_to_file(path, out_png):
                    return out_png
                break

    # 2. Verifica se e atalho direto pelo nome
    if aid in shortcuts:
        if extract_icon_to_file(shortcuts[aid], out_png):
            return out_png

    # 3. Verifica apps do Windows
    apps = scan_apps()
    if aid in apps:
        _name, target = apps[aid]
        if extract_icon_to_file(target, out_png):
            return out_png

    return None


# ---------- Captura de tela nativa no Windows (GDI/GDI+, sem PowerShell) ----------
def get_monitors():
    monitors = []
    def _enum(hMon, hdcMon, lprc, lParam):
        r = lprc.contents
        monitors.append((r.left, r.top, r.right - r.left, r.bottom - r.top))
        return True
    cb = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HMONITOR, wintypes.HDC, ctypes.POINTER(wintypes.RECT), wintypes.LPARAM)(_enum)
    user32.EnumDisplayMonitors(None, None, cb, 0)
    if not monitors:
        monitors.append((0, 0, user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)))
    return monitors


def get_display_bounds(display):
    monitors = get_monitors()
    idx = display - 1
    if 0 <= idx < len(monitors):
        return monitors[idx]
    return None


def cursor_frac(display):
    """Posicao do cursor como fracoes (x,y) da tela pedida, ou '' se estiver em outra tela."""
    try:
        b = get_display_bounds(display)
        if not b or b[2] <= 0 or b[3] <= 0:
            return ""
        pt = wintypes.POINT()
        user32.GetCursorPos(ctypes.byref(pt))
        fx, fy = (pt.x - b[0]) / b[2], (pt.y - b[1]) / b[3]
        if 0 <= fx <= 1 and 0 <= fy <= 1:
            return "%.4f,%.4f" % (fx, fy)
    except Exception:
        pass
    return ""


def native_grab(display, width, quality):
    """Fotografa a tela diretamente via Windows GDI e codifica com GDI+ (~25ms)."""
    os.makedirs(CACHE, exist_ok=True)
    b = get_display_bounds(display)
    if not b:
        return None
    x, y, w, h = b[0], b[1], b[2], b[3]

    with _gdi_lock:
        hdcScreen = user32.GetDC(None)
        if not hdcScreen:
            return None
        hdcMem = gdi32.CreateCompatibleDC(hdcScreen)
        if not hdcMem:
            user32.ReleaseDC(None, hdcScreen)
            return None
        hBitmap = gdi32.CreateCompatibleBitmap(hdcScreen, w, h)
        if not hBitmap:
            gdi32.DeleteDC(hdcMem)
            user32.ReleaseDC(None, hdcScreen)
            return None

        oldBitmap = gdi32.SelectObject(hdcMem, hBitmap)
        # SRCCOPY (0x00CC0020) | CAPTUREBLT (0x40000000)
        gdi32.BitBlt(hdcMem, 0, 0, w, h, hdcScreen, x, y, 0x00CC0020 | 0x40000000)
        gdi32.SelectObject(hdcMem, oldBitmap)
        gdi32.DeleteDC(hdcMem)
        user32.ReleaseDC(None, hdcScreen)

        pBitmap = ctypes.c_void_p()
        st = gdiplus.GdipCreateBitmapFromHBITMAP(hBitmap, None, ctypes.byref(pBitmap))
        gdi32.DeleteObject(hBitmap)
        if st != 0 or not pBitmap:
            return None

        # Redimensiona se a tela for maior que a largura solicitada
        pFinal = pBitmap
        if w > width:
            targetH = max(1, int(h * width / w))
            pThumb = ctypes.c_void_p()
            if gdiplus.GdipGetImageThumbnail(pBitmap, width, targetH, ctypes.byref(pThumb), None, None) == 0 and pThumb:
                pFinal = pThumb

        # Define parametros de qualidade JPEG
        ep = EncoderParameters()
        ep.Count = 1
        ep.Parameter[0].Guid = QUALITY_GUID
        ep.Parameter[0].NumberOfValues = 1
        ep.Parameter[0].Type = 4  # EncoderParameterValueTypeLong
        qval = ctypes.c_ulong(quality)
        ep.Parameter[0].Value = ctypes.addressof(qval)

        out_path = os.path.join(CACHE, "tela.jpg")
        st_save = gdiplus.GdipSaveImageToFile(pFinal, out_path, JPEG_CLSID, ctypes.byref(ep))
        if pFinal != pBitmap:
            gdiplus.GdipDisposeImage(pFinal)
        gdiplus.GdipDisposeImage(pBitmap)

        if st_save == 0 and os.path.exists(out_path):
            with open(out_path, "rb") as f:
                return f.read()

    return None


def grab(display):
    """Fotografa a tela pedida e devolve o JPEG."""
    width, quality = QUALITY[SETTINGS["quality"]]
    try:
        os.makedirs(CACHE, exist_ok=True)
        return native_grab(display, width, quality)
    except Exception:
        pass
    return None


class Grabber:
    """Captura a tela sem parar enquanto alguem esta olhando; cada pedido espera o
    proximo quadro novo, entao o iPad sempre recebe a imagem mais recente."""

    def __init__(self):
        self.cond = threading.Condition()
        self.seq = 0
        self.data = b""
        self.display = 1
        self.last_req = 0.0
        self.running = False
        self.fail = False

    def request(self, display, after, wait=2.5):
        with self.cond:
            self.last_req = time.time()
            if display != self.display:
                self.display = display
                self.data = b""
                self.fail = False
            if not self.running:
                self.running = True
                threading.Thread(target=self.loop, daemon=True).start()
            deadline = time.time() + wait
            while (self.seq <= after or not self.data) and not self.fail:
                remaining = deadline - time.time()
                if remaining <= 0:
                    break
                self.cond.wait(remaining)
            return self.seq, self.data, self.fail

    def loop(self):
        while True:
            with self.cond:
                if time.time() - self.last_req > 4:
                    self.running = False
                    return
                display = self.display
            data = grab(display)
            with self.cond:
                if display == self.display:
                    if data:
                        self.seq += 1
                        self.data = data
                        self.fail = False
                    else:
                        self.fail = True
                self.cond.notify_all()
            if not data:
                time.sleep(1)
            else:
                time.sleep(0.03)


GRABBER = Grabber()


# ---------- mouse e teclado no Windows ----------
_input_lock = threading.Lock()


def mouse(display, fx, fy, phase, right=False):
    """phase: click, down, move ou up. (fx, fy) = fracoes de 0 a 1 da tela. Devolve '' ou o erro."""
    with _input_lock:
        b = get_display_bounds(display)
        if not b or b[2] <= 0 or b[3] <= 0:
            return "tela nao encontrada"
        user32.SetCursorPos(int(b[0] + fx * b[2]), int(b[1] + fy * b[3]))
        down, up = (0x08, 0x10) if right else (0x02, 0x04)
        if phase in ("click", "down"):
            user32.mouse_event(down, 0, 0, 0, 0)
        if phase in ("click", "up"):
            user32.mouse_event(up, 0, 0, 0, 0)
        return ""


def utf16_units(text):
    raw = text.encode("utf-16-le")
    return [raw[i] | (raw[i + 1] << 8) for i in range(0, len(raw), 2)]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", wintypes.WPARAM)]


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD),
                ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD),
                ("dwExtraInfo", wintypes.WPARAM)]


class INPUTUNION(ctypes.Union):
    _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("u", INPUTUNION)]


def win_unicode(unit):
    for flags in (0x0004, 0x0004 | 0x0002):
        inp = INPUT(type=1)
        inp.u.ki = KEYBDINPUT(0, unit, flags, 0, 0)
        user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))


def keyboard(text="", key=""):
    """Digita um texto ou aperta uma tecla especial. Devolve '' ou o erro."""
    with _input_lock:
        if key:
            win_key(WIN_KEYS[key])
        for ch in text:
            if ch in "\r\n":
                win_key(0x0D)
            else:
                for unit in utf16_units(ch):
                    win_unicode(unit)
        return ""


# ---------- gadgets da tela inicial: CPU, memoria e disco ----------
_stats = {"t": 0.0, "data": {}, "cpu_prev": None}
_stats_lock = threading.Lock()


def win_stats():
    out = {}
    k32 = ctypes.windll.kernel32
    try:
        class MEM(ctypes.Structure):
            _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong)] + [
                (n, ctypes.c_ulonglong) for n in ("a", "b", "c", "d", "e", "f", "g")]
        ms = MEM()
        ms.length = ctypes.sizeof(MEM)
        if k32.GlobalMemoryStatusEx(ctypes.byref(ms)):
            out["mem"] = int(ms.load)
    except Exception:
        pass
    try:
        idle, kern, user = ctypes.c_ulonglong(), ctypes.c_ulonglong(), ctypes.c_ulonglong()
        if k32.GetSystemTimes(ctypes.byref(idle), ctypes.byref(kern), ctypes.byref(user)):
            cur = (idle.value, kern.value + user.value)
            prev = _stats["cpu_prev"]
            _stats["cpu_prev"] = cur
            if prev and cur[1] > prev[1]:
                busy = 1 - (cur[0] - prev[0]) / (cur[1] - prev[1])
                out["cpu"] = max(0, min(100, round(busy * 100)))
    except Exception:
        pass
    return out


def get_stats():
    with _stats_lock:
        if time.time() - _stats["t"] < 3 and _stats["data"]:
            return _stats["data"]
        data = {}
        try:
            data = win_stats()
        except Exception:
            data = {}
        try:
            du = shutil.disk_usage(os.path.expanduser("~"))
            data["disk"] = {"free_gb": round(du.free / 1e9), "pct": round(du.used * 100 / du.total)}
        except Exception:
            pass
        _stats.update(t=time.time(), data=data)
        return data


# ---------- previsao do tempo (Open-Meteo, sem cadastro) ----------
_wx = {"t": 0.0, "city": "", "data": None}
_wx_lock = threading.Lock()


def http_json(url):
    out = subprocess.run(["curl", "-s", "--max-time", "8", url], capture_output=True,
                         timeout=12, creationflags=NOWIN).stdout
    return json.loads(out.decode("utf-8"))


def _round(v):
    return None if v is None else int(round(float(v)))


def get_weather():
    city = SETTINGS["city"]
    if not city:
        return {"city": ""}
    with _wx_lock:
        if _wx["city"] == city and _wx["data"] and time.time() - _wx["t"] < 1200:
            return _wx["data"]
        try:
            geo = http_json("https://geocoding-api.open-meteo.com/v1/search?count=1&language=pt&name="
                            + quote(city))
            place = geo["results"][0]
            fc = http_json(
                "https://api.open-meteo.com/v1/forecast?latitude=%s&longitude=%s"
                "&current=temperature_2m,weather_code"
                "&daily=weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max"
                "&timezone=auto&forecast_days=4" % (place["latitude"], place["longitude"]))
            cur, daily = fc.get("current") or {}, fc.get("daily") or {}
            rain = daily.get("precipitation_probability_max") or []
            days = []
            for i, date in enumerate((daily.get("time") or [])[:4]):
                days.append({"date": date,
                             "max": _round(daily["temperature_2m_max"][i]),
                             "min": _round(daily["temperature_2m_min"][i]),
                             "code": daily["weather_code"][i],
                             "rain": rain[i] if i < len(rain) else None})
            data = {"city": place.get("name") or city, "temp": _round(cur.get("temperature_2m")),
                    "code": cur.get("weather_code"), "days": days}
            _wx.update(t=time.time(), city=city, data=data)
            return data
        except Exception:
            data = {"city": city, "error": True}
            _wx.update(t=time.time() - 1140, city=city, data=data)
            return data


# ---------- fotos do gadget (pasta Fotos; o iPad tambem pode enviar) ----------
PHOTO_EXTS = (".jpg", ".jpeg", ".png")


def list_photos():
    try:
        return sorted(os.path.join(PHOTO_DIR, f) for f in os.listdir(PHOTO_DIR)
                      if f.lower().endswith(PHOTO_EXTS) and not f.startswith("."))[:300]
    except OSError:
        return []


def photo_bytes(path):
    """Devolve (dados, tipo)."""
    with open(path, "rb") as f:
        return f.read(), "image/png" if path.lower().endswith(".png") else "image/jpeg"


def read_note():
    try:
        with open(NOTE_PATH, encoding="utf-8") as f:
            return f.read()
    except OSError:
        return ""


def client_ip(handler):
    raw = handler.client_address[0].split("%")[0]
    ip = ipaddress.ip_address(raw)
    if getattr(ip, "ipv4_mapped", None):
        ip = ip.ipv4_mapped
    return ip


def local_address():
    ip = ""
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("10.255.255.255", 1))
        ip = s.getsockname()[0]
        s.close()
    except Exception:
        pass
    return ip


SETUP_HTML = """<!doctype html><meta charset='utf-8'><title>Streampad</title>
<body style='font-family:Segoe UI,sans-serif;background:#111;color:#eee;padding:60px;line-height:1.6'>
<h1>Streampad instalado</h1>
<p>No iPad, conecte na mesma rede Wi-Fi, abra o Safari e digite este endere&ccedil;o:</p>
<p style='font-size:34px;font-family:Consolas,monospace;color:#7dd3fc'>%s</p>
<p style='color:#aaa'>Se o endere&ccedil;o parar de funcionar depois de reiniciar
o roteador, abra esta p&aacute;gina de novo para ver o novo.</p>
<p>Depois toque em Compartilhar &rarr; <b>Adicionar &agrave; Tela de In&iacute;cio</b>.</p>
<p><a style='color:#aaa' href='/?k=%s'>Ver o painel aqui no computador</a></p></body>"""


class Handler(BaseHTTPRequestHandler):
    server_version = "Streampad/5.0"
    protocol_version = "HTTP/1.1"

    def setup(self):
        try:
            self.connection.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        except Exception:
            pass
        BaseHTTPRequestHandler.setup(self)

    def address_string(self):
        return self.client_address[0]

    def log_message(self, fmt, *args):
        pass

    def send(self, code, body, ctype="application/json; charset=utf-8", extra=None):
        if isinstance(body, (dict, list)):
            body = json.dumps(body, ensure_ascii=False)
        if isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def allowed(self, query):
        try:
            ip = client_ip(self)
        except ValueError:
            return False
        if not (ip.is_private or ip.is_loopback or ip.is_link_local):
            return False
        key = str((query.get("k") or [self.headers.get("X-Key", "")])[0])
        if is_remote(self):
            return bool(SETTINGS["remote"] and REMOTE_TOKEN) and hmac.compare_digest(key, REMOTE_TOKEN)
        return hmac.compare_digest(key, TOKEN)

    def items(self):
        apps = scan_apps()
        all_apps = sorted(({"id": a, "name": n} for a, (n, _p) in apps.items()),
                          key=lambda x: x["name"].lower())
        TUNNEL.sync()
        photos = list_photos()
        stamp = hashlib.md5("|".join(photos).encode("utf-8")).hexdigest()[:8]
        s_files = win_shortcut_files()
        shortcut_items = [{"name": n, "id": "sc_" + app_id(n)} for n in sorted(s_files, key=str.lower)]
        mons = get_monitors()
        monitors_info = []
        for i, m in enumerate(mons):
            lbl = "Tela 1 (Principal)" if i == 0 else ("Tela 2 (Segunda Tela)" if i == 1 else f"Tela {i + 1}")
            monitors_info.append({"id": i + 1, "name": lbl, "width": m[2], "height": m[3]})
        return {"favorites": resolve_favorites(apps),
                "shortcuts": [s["name"] for s in shortcut_items],
                "shortcut_items": shortcut_items,
                "monitors": monitors_info,
                "monitor_count": len(mons),
                "apps": all_apps, "settings": SETTINGS, "accents": list(ACCENTS),
                "note": read_note(), "max_favs": MAX_FAVS,
                "photos": len(photos), "photov": stamp, "photo_dir": PHOTO_DIR,
                "remote": None if is_remote(self) else TUNNEL.status(),
                "wallv": int(os.path.getmtime(WALLPAPER)) if os.path.exists(WALLPAPER) else 0,
                "diag": {"touch": True, "python": sys.executable,
                         "os": "win", "shortcut_dir": SHORTCUT_DIR}}

    def do_GET(self):
        url = urlparse(self.path)
        query = parse_qs(url.query)
        if url.path == "/setup":
            if is_remote(self) or not client_ip(self).is_loopback:
                return self.send(403, "Abra esta pagina no proprio computador.", "text/plain; charset=utf-8")
            ip = local_address()
            addr = "http://%s:%d/?k=%s" % (ip, PORT, TOKEN) if ip else "(sem rede)"
            return self.send(200, SETUP_HTML % (addr, TOKEN), "text/html; charset=utf-8")
        if not self.allowed(query):
            return self.send(403, "Codigo invalido ou fora da rede local.", "text/plain; charset=utf-8")
        if url.path == "/":
            with open(os.path.join(BASE, "panel.html"), encoding="utf-8") as f:
                return self.send(200, f.read(), "text/html; charset=utf-8")
        if url.path == "/api/items":
            return self.send(200, self.items())
        if url.path == "/api/stats":
            return self.send(200, get_stats())
        if url.path == "/screen.jpg":
            try:
                display = max(1, min(6, int((query.get("d") or ["1"])[0])))
                after = int((query.get("after") or ["0"])[0])
            except ValueError:
                display, after = 1, 0
            seq, data, fail = GRABBER.request(display, after)
            if fail or not data:
                return self.send(503, "sem imagem", "text/plain; charset=utf-8")
            return self.send(200, data, "image/jpeg",
                             {"X-Seq": str(seq), "X-Cursor": cursor_frac(display)})
        if url.path.startswith("/icon/"):
            aid = url.path[6:]
            png = get_icon_png_by_id(aid)
            if not png or not os.path.exists(png):
                return self.send(404, "", "text/plain")
            with open(png, "rb") as f:
                data = f.read()
            self.send_response(200)
            self.send_header("Content-Type", "image/png")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "public, max-age=86400")
            self.end_headers()
            self.wfile.write(data)
            return
        if url.path == "/api/weather":
            return self.send(200, get_weather())
        if url.path.startswith("/photo/"):
            photos = list_photos()
            try:
                data, ctype = photo_bytes(photos[int(url.path[7:])])
            except (ValueError, IndexError, OSError):
                data, ctype = None, ""
            if not data:
                return self.send(404, "", "text/plain")
            return self.send(200, data, ctype)
        if url.path == "/wallpaper.jpg":
            if not os.path.exists(WALLPAPER):
                return self.send(404, "", "text/plain")
            with open(WALLPAPER, "rb") as f:
                return self.send(200, f.read(), "image/jpeg")
        self.send(404, "", "text/plain")

    def do_POST(self):
        url = urlparse(self.path)
        try:
            length = int(self.headers.get("Content-Length", 0))
        except ValueError:
            length = 0
        if length > (6000000 if url.path in ("/api/wallpaper", "/api/photo") else 65536):
            self.close_connection = True
            return self.send(413, {"ok": False, "error": "arquivo grande demais"})
        body = self.rfile.read(length) if length > 0 else b""
        if not self.allowed(parse_qs(url.query)):
            return self.send(403, {"ok": False, "error": "acesso negado"})
        try:
            data = json.loads(body.decode("utf-8"))
            if not isinstance(data, dict):
                raise ValueError
        except Exception:
            return self.send(400, {"ok": False, "error": "pedido invalido"})
        if url.path == "/api/wallpaper":
            try:
                img = base64.b64decode(str(data.get("image", "")).split(",", 1)[-1])
            except Exception:
                img = b""
            if img[:2] != b"\xff\xd8":
                return self.send(400, {"ok": False, "error": "imagem invalida"})
            with open(WALLPAPER, "wb") as f:
                f.write(img)
            new = dict(SETTINGS)
            new["wallpaper"] = "photo"
            save_settings(new, allow_remote=False)
            out = self.items()
            out["ok"] = True
            return self.send(200, out)
        if url.path == "/api/photo":
            try:
                img = base64.b64decode(str(data.get("image", "")).split(",", 1)[-1])
            except Exception:
                img = b""
            if img[:2] != b"\xff\xd8":
                return self.send(400, {"ok": False, "error": "imagem invalida"})
            os.makedirs(PHOTO_DIR, exist_ok=True)
            with open(os.path.join(PHOTO_DIR, "ipad_%d.jpg" % int(time.time() * 1000)), "wb") as f:
                f.write(img)
            out = self.items()
            out["ok"] = True
            return self.send(200, out)
        if url.path == "/api/photos_clear":
            for path in list_photos():
                if os.path.basename(path).startswith("ipad_"):
                    try:
                        os.remove(path)
                    except OSError:
                        pass
            out = self.items()
            out["ok"] = True
            return self.send(200, out)
        if url.path == "/api/note":
            with open(NOTE_PATH, "w", encoding="utf-8") as f:
                f.write(str(data.get("text", ""))[:5000])
            return self.send(200, {"ok": True})
        if url.path == "/api/config":
            save_settings(data, allow_remote=not is_remote(self))
            out = self.items()
            out["ok"] = True
            return self.send(200, out)
        if url.path != "/api/run":
            return self.send(404, {"ok": False})
        try:
            return self.run(data)
        except Exception as exc:
            return self.send(500, {"ok": False, "error": str(exc)})

    def run(self, data):
        kind = data.get("kind")
        if kind == "fav":
            favs = SETTINGS["favorites"]
            idx = data.get("index")
            if not isinstance(idx, int) or not 0 <= idx < len(favs):
                return self.send(404, {"ok": False, "error": "favorito nao encontrado"})
            fav = favs[idx]
            if fav["kind"] == "url":
                if fav.get("where") == "ipad":
                    return self.send(200, {"ok": True})
                return self.send(200, {"ok": open_url(fav["url"])})
            if fav["kind"] == "app":
                data = {"id": find_app(scan_apps(), fav["name"])}
                kind = "app"
            else:
                data = {"name": fav["name"]}
                kind = "shortcut"
        if kind == "app":
            entry = scan_apps().get(str(data.get("id", "")))
            if not entry:
                return self.send(404, {"ok": False, "error": "app nao encontrado"})
            return self.send(200, {"ok": open_app(entry[1])})
        if kind == "shortcut":
            name = str(data.get("name", ""))
            if name not in list_shortcuts():
                return self.send(404, {"ok": False, "error": "atalho nao encontrado"})
            return self.send(200, {"ok": run_shortcut(name)})
        if kind == "action":
            action = str(data.get("id", ""))
            if action not in ACTION_IDS:
                return self.send(404, {"ok": False, "error": "acao desconhecida"})
            return self.send(200, {"ok": run_action(action)})
        if kind in ("click", "mouse"):
            phase = "click" if kind == "click" else data.get("phase")
            try:
                display = int(data.get("d", 1))
                fx, fy = float(data.get("x")), float(data.get("y"))
            except (TypeError, ValueError):
                return self.send(400, {"ok": False, "error": "pedido invalido"})
            if phase not in ("click", "down", "move", "up") or not (
                    1 <= display <= 6 and 0 <= fx <= 1 and 0 <= fy <= 1):
                return self.send(400, {"ok": False, "error": "pedido invalido"})
            err = mouse(display, fx, fy, phase, bool(data.get("right")))
            return self.send(200, {"ok": not err, "error": err})
        if kind == "key":
            text = str(data.get("text", ""))[:500]
            key = str(data.get("key", ""))
            if (key and key not in WIN_KEYS) or not (text or key):
                return self.send(400, {"ok": False, "error": "pedido invalido"})
            err = keyboard(text, key)
            return self.send(200, {"ok": not err, "error": err})
        return self.send(400, {"ok": False, "error": "tipo desconhecido"})


class Server(ThreadingMixIn, HTTPServer):
    daemon_threads = True
    allow_reuse_address = True
    request_queue_size = 32
    address_family = socket.AF_INET6

    def server_bind(self):
        try:
            self.socket.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 0)
        except Exception:
            pass
        HTTPServer.server_bind(self)


if __name__ == "__main__":
    try:
        with open(os.path.join(BASE, "server.pid"), "w") as f:
            f.write(str(os.getpid()))
    except OSError:
        pass
    try:
        httpd = Server(("::", PORT), Handler)
    except OSError:
        Server.address_family = socket.AF_INET
        httpd = Server(("0.0.0.0", PORT), Handler)
    os.makedirs(PHOTO_DIR, exist_ok=True)
    os.makedirs(CACHE, exist_ok=True)
    TUNNEL.sync()
    httpd.serve_forever()
