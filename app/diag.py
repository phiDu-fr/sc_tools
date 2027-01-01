"""API de la page www/diag.html : découverte et correction des enceintes."""
import os, re, shutil, socket, subprocess, threading, time, urllib.request
import xml.etree.ElementTree as ET
from flask import Blueprint, jsonify, request

diag_bp = Blueprint("diag_bp", __name__)

TOOLS = "/home/pi/sc_tools/tools"
ENV_FILE = "/home/pi/sc_tools/.env"      # lu par rootST.sh
DATA = "/data"
ADDR = os.environ.get("SC_MARGE_ADDR", "")
PORT = os.environ.get("SC_MARGE_PORT", "8000")
ACCOUNT = os.environ.get("SC_MARGE_ACCOUNT", "")
MARGE = f"http://{ADDR}:{PORT}/marge"

speakers = {}                             # ip -> état lu sur l'enceinte
job = {"busy": False, "label": "", "ip": "", "log": "", "ok": None}
lock = threading.Lock()


def fetch(url, timeout=4):
    with urllib.request.urlopen(url, timeout=timeout) as r:
        return r.read()


def ssh_open(ip):
    try:
        socket.create_connection((ip, 22), 1.5).close()
        return True
    except OSError:
        return False


def inspect(ip):
    s = {"ip": ip, "api": False, "ssh": ssh_open(ip)}
    try:
        x = ET.fromstring(fetch(f"http://{ip}:8090/info"))
        s.update(api=True, id=x.get("deviceID", ""), name=x.findtext("name", ""),
                 type=x.findtext("type", ""),
                 account=x.findtext("margeAccountUUID", ""),
                 marge=x.findtext("margeURL", ""))
    except Exception:
        pass
    return s


def known_ids():
    """deviceID présents dans /full ; None si la vérification est impossible."""
    try:
        x = ET.fromstring(fetch(f"http://127.0.0.1:{PORT}/marge/streaming/account/{ACCOUNT}/full"))
        return {d.get("deviceid", "").upper() for d in x.iter("device")}
    except Exception:
        return None


def run(cmd, timeout):
    p = subprocess.run(cmd, capture_output=True, text=True, errors="replace", timeout=timeout)
    return p.returncode, p.stdout + p.stderr


def scan():
    _, out = run(["bash", f"{TOOLS}/discoverST.sh", "-b"], 180)
    ips = sorted(set(re.findall(r"IP\s*:\s*(\d+\.\d+\.\d+\.\d+)", out)),
                 key=socket.inet_aton)
    found = {ip: inspect(ip) for ip in ips}
    speakers.clear()
    speakers.update(found)
    return True, out


def wait_and_refresh(ip):
    time.sleep(25)                        # laisse le redémarrage commencer
    for _ in range(30):
        s = inspect(ip)
        if s["api"]:
            break
        time.sleep(4)
    speakers[ip] = s


def fix(action, ip, permanent):
    suffix = ip.rsplit(".", 1)[1]
    if action == "account":
        code, out = run(["bash", f"{TOOLS}/change_accountId.sh", suffix, ACCOUNT], 60)
    elif action == "marge":
        code, out = run(["bash", f"{TOOLS}/change_marge.sh", suffix,
                         ADDR.rsplit(".", 1)[1], PORT], 90)
    elif action == "ssh":
        db = os.environ.get("SC_SOUNDCORK_DB", "")
        if not os.path.isfile(ENV_FILE) or not os.path.isdir(db):
            return False, ("Montages Docker manquants : .env et SC_SOUNDCORK_DB "
                           "doivent être visibles dans le conteneur.")
        src = f"{DATA}/{ACCOUNT}/Sources.xml"
        if os.path.isfile(src):
            shutil.copy2(src, src + ".bak")   # rootST.sh écrase ce fichier
        try:
            code, out = run(["bash", f"{TOOLS}/rootST.sh", suffix]
                            + (["-p"] if permanent else [])
                            + (["-k"] if os.path.isfile(src) and os.path.getsize(src) else []), 360)
        finally:
            if os.path.isfile(src + ".bak") and (
                    not os.path.isfile(src) or os.path.getsize(src) == 0):
                shutil.copy2(src + ".bak", src)
    else:
        return add_to_data(ip)
    wait_and_refresh(ip)
    return code == 0, out


def add_to_data(ip):
    s = inspect(ip)
    if not re.fullmatch(r"[0-9A-Fa-f]{12}", s.get("id", "")):
        return False, "deviceID illisible sur /info."
    folder = f"{DATA}/{ACCOUNT}/devices/{s['id']}"
    created = not os.path.isdir(folder)
    os.makedirs(folder, exist_ok=True)
    tmp = f"{folder}/DeviceInfo.tmp"
    try:
        code, out = run(["curl", "-sf", "--max-time", "8",
                         f"http://{ip}:8090/info", "-o", tmp], 15)
        x = ET.parse(tmp).getroot()
        cats = {c.findtext("componentCategory") for c in x.iter("component")
                if c.find("serialNumber") is not None}
        # un fichier incomplet ferait échouer /full pour tout le compte
        if code or not {"SCM", "PackagedProduct"} <= cats:
            raise ValueError("réponse /info incomplète")
        os.replace(tmp, f"{folder}/DeviceInfo.xml")
    except Exception as e:
        if os.path.exists(tmp):
            os.remove(tmp)
        if created:
            os.rmdir(folder)
        return False, f"Ajout impossible : {e}"
    presets = f"{DATA}/{ACCOUNT}/Presets.xml"
    if os.path.isfile(presets):
        os.utime(presets)                 # change l'ETag du compte
    speakers[ip] = s
    return True, f"Enregistré dans {folder}/DeviceInfo.xml"


def start(label, ip, func, *args):
    with lock:
        if job["busy"]:
            return jsonify(error="Une opération est déjà en cours."), 409
        job.update(busy=True, label=label, ip=ip, log="", ok=None)

    def worker():
        try:
            ok, log = func(*args)
        except Exception as e:
            ok, log = False, str(e)
        job.update(busy=False, ok=ok, log=log[-6000:])

    threading.Thread(target=worker, daemon=True).start()
    return jsonify(started=True), 202


@diag_bp.get("/api/diag/state")
def state():
    ids = known_ids()
    rows = []
    for s in list(speakers.values()):
        rows.append(dict(s,
            account_ok=s.get("account") == ACCOUNT,
            marge_ok=s.get("marge", "").rstrip("/") == MARGE,
            known=None if ids is None or not s["api"] else s["id"].upper() in ids))
    return jsonify(speakers=rows, job=job, account=ACCOUNT, marge=MARGE)


@diag_bp.post("/api/diag/scan")
def api_scan():
    if not request.is_json:
        return jsonify(error="Requête refusée."), 415
    return start("Recherche des enceintes", "", scan)


@diag_bp.post("/api/diag/fix")
def api_fix():
    d = request.get_json(silent=True) or {}
    ip, action = d.get("ip"), d.get("action")
    if ip not in speakers or action not in ("account", "marge", "ssh", "add"):
        return jsonify(error="Enceinte ou action inconnue : relancez la recherche."), 400
    if not ACCOUNT.isdigit() or not ADDR:
        return jsonify(error="SC_MARGE_ACCOUNT ou SC_MARGE_ADDR manquant dans .env."), 500
    # les scripts reconstruisent l'IP à partir du réseau du serveur
    local = subprocess.run(["hostname", "-I"], capture_output=True, text=True).stdout.split()
    net = local[0].rsplit(".", 1)[0] if local else ""
    if ip.rsplit(".", 1)[0] != net or (action == "marge" and ADDR.rsplit(".", 1)[0] != net):
        return jsonify(error="Adresse hors du réseau du serveur."), 400
    label = {"account": "Changement de compte", "marge": "Changement de marge",
             "ssh": "Ouverture SSH", "add": "Ajout dans data"}[action]
    return start(label, ip, fix, action, ip, bool(d.get("permanent")))
