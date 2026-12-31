# Streampad - instalador para Windows (chamado pelo "Instalar no Windows.bat").
import json
import os
import secrets
import shutil
import subprocess
import sys
import time
import urllib.request
import webbrowser

SRC = os.path.dirname(os.path.abspath(__file__))
DEST = os.path.join(os.environ["LOCALAPPDATA"], "Streampad")
STARTUP = os.path.join(os.environ["APPDATA"], "Microsoft", "Windows", "Start Menu",
                       "Programs", "Startup", "Streampad.vbs")
PORT = 8787

# Limpa inicializador antigo com nome IpadRock, se existir
old_startup = os.path.join(os.environ["APPDATA"], "Microsoft", "Windows", "Start Menu",
                           "Programs", "Startup", "IpadRock.vbs")
if os.path.exists(old_startup):
    try:
        os.remove(old_startup)
    except Exception:
        pass

# Migra configuracoes anteriores do IpadRock, se houver
old_dest = os.path.join(os.environ["LOCALAPPDATA"], "IpadRock")
if os.path.exists(old_dest) and not os.path.exists(DEST):
    try:
        shutil.copytree(old_dest, DEST)
    except Exception:
        pass

for d in ("Atalhos", "Fotos", "icones"):
    os.makedirs(os.path.join(DEST, d), exist_ok=True)

# Para a versao que estiver rodando, se houver.
pid_file = os.path.join(DEST, "server.pid")
if os.path.exists(pid_file):
    try:
        with open(pid_file) as f:
            subprocess.run(["taskkill", "/PID", f.read().strip(), "/F"], capture_output=True)
        time.sleep(1)
    except Exception:
        pass

for name in ("server.py", "panel.html"):
    shutil.copy(os.path.join(SRC, name), os.path.join(DEST, name))

config = os.path.join(DEST, "config.json")
if not os.path.exists(config):
    alphabet = "abcdefghjkmnpqrstuvwxyz23456789"
    token = "".join(secrets.choice(alphabet) for _ in range(6))
    with open(config, "w", encoding="utf-8") as f:
        json.dump({"port": PORT, "token": token, "favorites": []}, f, indent=2)

pyw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
if not os.path.exists(pyw):
    pyw = sys.executable
server = os.path.join(DEST, "server.py")

# Inicia junto com o Windows, sem janela.
with open(STARTUP, "w", encoding="utf-16") as f:
    f.write('CreateObject("WScript.Shell").Run """%s"" ""%s""", 0, False\r\n' % (pyw, server))

subprocess.Popen([pyw, server], cwd=DEST, close_fds=True,
                 creationflags=0x00000008 | 0x00000200)

for _ in range(20):
    try:
        urllib.request.urlopen("http://localhost:%d/setup" % PORT, timeout=2).read()
        print("Streampad instalado. Abrindo a pagina com o endereco para o iPad...")
        print("Se o Windows perguntar sobre o firewall, permita em redes privadas.")
        webbrowser.open("http://localhost:%d/setup" % PORT)
        sys.exit(0)
    except Exception:
        time.sleep(1)
print("O programa nao respondeu. Reinicie o computador e abra http://localhost:%d/setup" % PORT)
sys.exit(1)
