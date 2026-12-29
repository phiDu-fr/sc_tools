"""Version 1 : Marge, groupes stéréo, Orion et registre BMX (Radio Browser).
Hors périmètre : Spotify, TuneIn, SiriusXM, /admin, /miniapp."""
import json
import logging
import re
import threading
import time
import xml.etree.ElementTree as ET
from pathlib import Path

from flask import Blueprint, Flask, Response, abort, request, send_from_directory
from werkzeug.serving import make_server

from . import bmx, marge
from .config import Settings
from .constants import ACCOUNT_RE, DEVICE_RE, GROUP_RE
from .datastore import DataStore
from .errors import HTTPException
from .model import BmxResponse
from .utils import strip_element_text

HERE = Path(__file__).parent
BOSE = "application/vnd.bose.streaming-v1.2+xml"
STARTUP = int(time.time() * 1000)

settings = Settings()
datastore = DataStore()
bp = Blueprint("soundcork", __name__)
PATTERNS = {"account": ACCOUNT_RE, "device": DEVICE_RE, "device_id": DEVICE_RE, "group": GROUP_RE}
ACC = "/marge/streaming/account/<account>"


@bp.before_request
def check_ids():
    # ces valeurs servent à construire des chemins de fichiers
    for name, value in (request.view_args or {}).items():
        if name in PATTERNS and request.path.startswith("/marge/streaming/account/"):
            if not re.fullmatch(PATTERNS[name], value):
                abort(422)


def now_ms():
    return str(int(time.time() * 1000))


def xml(body, status=200, headers=None):
    if isinstance(body, ET.Element):
        body = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>' + ET.tostring(body, encoding="unicode")
    return Response(body, status, headers, content_type=BOSE)


def cached(kind, account, build, status=200, headers=None):
    """ETag calculé avant traitement ; 304 si l'enceinte a déjà la version."""
    etag = str(getattr(datastore, f"etag_for_{kind}")(account))
    if request.method == "GET" and etag in request.headers.get("If-None-Match", ""):
        return Response(status=304, headers={"ETag": etag})
    response = xml(build(), status, headers)
    response.headers["ETag"] = etag
    return response


def body():
    return request.get_data()


# --- démarrage et informations générales ---
@bp.post("/marge/streaming/support/power_on")
def power_on():
    if marge.update_device_poweron(datastore, body()):
        return Response(status=200)
    return xml('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
               "<status><message>Device does not exist</message><status-code>4012</status-code></status>", 400)


@bp.get("/marge/streaming/sourceproviders")
def sourceproviders():
    root = ET.Element("sourceProviders")
    for p in marge.source_providers():
        item = ET.SubElement(root, "sourceprovider", id=str(p.id))
        ET.SubElement(item, "createdOn").text = p.created_on
        ET.SubElement(item, "name").text = p.name
        ET.SubElement(item, "updatedOn").text = p.updated_on
    return xml(root, headers={"ETag": now_ms()})


@bp.get("/marge/streaming/resources/api_versions.xml")
def api_versions():
    return send_from_directory(HERE / "resources", "api-versions.xml")


@bp.get("/marge/streaming/software/update/account/<account>")
def software_update(account):
    return xml(marge.software_update_xml(), headers={"ETag": "1663726921993"})


@bp.get("/marge/streaming/device/<device_id>/streaming_token")
def streaming_token(device_id):
    return Response(status=200, headers={"Authorization": "c3dvcmRmaXNoCg==", "ETag": now_ms()})


@bp.post("/marge/streaming/account/login")
def login():
    try:
        user = strip_element_text(ET.fromstring(body()).find("username"))[:7]
    except Exception:
        user = ""
    if not re.fullmatch(ACCOUNT_RE, user):
        return xml("<status><message>Account Login failure.</message><status-code>4024</status-code></status>", 400)
    root = ET.Element("account", id=user)
    for tag, text in (("accountStatus", "OK"), ("mode", "global"), ("preferredLanguage", "en")):
        ET.SubElement(root, tag).text = text
    return xml(root, headers={"ETag": str(STARTUP), "Credentials": "3432143243243432143fdafd"})


# --- lectures du compte ---
@bp.get(f"{ACC}/device/<device>/presets")
def presets(account, device):
    return cached("presets", account, lambda: marge.presets_xml(datastore, account, device))


@bp.get(f"{ACC}/presets/all")
def presets_all(account):
    return cached("presets", account, lambda: marge.presets_xml(datastore, account))


@bp.get(f"{ACC}/device/<device>/recents")
def recents(account, device):
    return cached("recents", account, lambda: marge.recents_xml(datastore, account, device))


@bp.get(f"{ACC}/provider_settings")
def provider_settings(account):
    return cached("sources", account, lambda: marge.provider_settings_xml(account),
                  headers={"method_name": "getProviderSettings"})


@bp.post("/marge/streaming/music/musicprovider/<provider_id>/is_eligible")
@bp.post("/marge/streaming/music/musicprovider/<provider_id>/trial/is_eligible")
def eligibility(provider_id):
    return xml(marge.provider_settings_xml("fake", provider_id))


# --- écritures ---
@bp.put(f"{ACC}/device/<device>/preset/<int:number>")
def put_preset(account, device, number):
    return cached("presets", account, lambda: marge.update_preset(datastore, account, device, number, body()))


@bp.delete(f"{ACC}/device/<device>/preset/<int:number>")
def delete_preset(account, device, number):
    marge.delete_preset(datastore, account, device, number)
    return xml("")


@bp.post(f"{ACC}/device/<device>/recent")
def post_recent(account, device):
    return cached("recents", account, lambda: marge.add_recent(datastore, account, device, body()))


@bp.post(f"{ACC}/device/")
def post_device(account):
    return cached("account", account,
                  lambda: marge.add_device_to_account(datastore, account, body().decode())[1], 201,
                  {"method_name": "addDevice", "access-control-expose-headers": "Credentials"})


@bp.put(f"{ACC}/device/<device_id>")
def put_device(account, device_id):
    return cached("account", account, lambda: marge.rename_device(datastore, account, device_id, body().decode()),
                  headers={"method_name": "putDevice"})


def removed(method, account, kind, item):
    return Response(status=200, headers={
        "method_name": method, "location": f"{settings.base_url}/marge/account/{account}/{kind}/{item}"})


@bp.delete(f"{ACC}/device/<device>")
def delete_device(account, device):
    marge.remove_device_from_account(datastore, account, device)
    return removed("removeDevice", account, "device", device)


@bp.post(f"{ACC}/source")
def post_source(account):
    return cached("account", account, lambda: marge.add_source_to_account(datastore, account, body().decode()),
                  201, {"method_name": "addSource"})


@bp.delete(f"{ACC}/source/<source_id>")
def delete_source(account, source_id):
    marge.remove_source_from_account(datastore, account, source_id)
    return removed("removeSource", account, "source", source_id)


# --- groupes stéréo (SoundTouch 10) ---
@bp.get(f"{ACC}/device/<device>/group")
def get_group(account, device):
    return xml(marge.get_device_group_xml(datastore, account, device))


@bp.post(f"{ACC}/group")
def add_group(account):
    return xml(marge.add_group(datastore, account, body().decode()))


@bp.post(f"{ACC}/group/<group>")
def modify_group(account, group):
    try:
        return xml(marge.modify_group(datastore, account, group, body().decode()))
    except (ET.ParseError, UnicodeDecodeError):
        return xml("<error>Invalid XML payload</error>", 400)


@bp.delete(f"{ACC}/group/<group>")
def delete_group(account, group):
    if not datastore.account_exists(account):
        return xml(f"<error>Account {account} not found</error>", 400)
    error = datastore.delete_group(account, group)
    if error:
        return xml(f"<error>{error}</error>", 400)
    return xml(f"<status>Group {group} deleted successfully</status>")


# --- BMX, médias, mises à jour, statistiques ---
def registry():
    return json.loads(bmx.bmx_services_json(settings))


@bp.get("/bmx/registry/v1/services")
def services():
    data = BmxResponse.model_validate(registry())
    return Response(data.model_dump_json(by_alias=True, exclude_none=True), content_type="application/json")


@bp.get("/core02/svc-bmx-adapter-orion/prod/orion")
def orion():
    service = next(s for s in registry()["bmx_services"] if s["id"]["name"] == "LOCAL_INTERNET_RADIO")
    return service


@bp.get("/core02/svc-bmx-adapter-orion/prod/orion/station")
def orion_station():
    # un "+" non encodé dans l'URL arrive sous forme d'espace
    data = request.args.get("data", "").replace(" ", "+")
    result = bmx.play_custom_stream(data)
    return Response(result.model_dump_json(by_alias=True), content_type="application/json")


@bp.get("/media/<filename>")
def media(filename):
    return send_from_directory(HERE / "media", filename)


@bp.get("/updates/soundtouch")
def updates():
    return Response((HERE / "swupdate.xml").read_bytes(), content_type="application/xml")


@bp.post("/v1/scmudc/<device_id>")
@bp.post("/v1/stapp/<device_id>")
def stats(device_id):
    return Response(status=200)


# les routes de lecture restantes, identiques dans leur forme
for rule, kind, build in (
    (f"{ACC}/full", "account", marge.account_full_xml),
    (f"{ACC}/devices", "account", marge.account_devices_xml),
    (f"{ACC}/sources", "sources", marge.account_sources_xml),
):
    method = {marge.account_full_xml: "getFullAccount", marge.account_devices_xml: "getDevices"}.get(build)
    bp.add_url_rule(rule, f"get_{rule.rsplit('/', 1)[1]}",
                    lambda account, kind=kind, build=build, method=method: cached(
                        kind, account, lambda: build(account, datastore),
                        headers={"method_name": method} if method else None))


def create_app():
    app = Flask(__name__, static_folder=None)
    # comme Soundcork : une barre oblique finale (".../group/") est acceptée
    app.url_map.strict_slashes = False
    app.register_blueprint(bp)

    @app.errorhandler(HTTPException)
    def on_error(error):
        return Response(str(error.detail), error.status_code, content_type="text/plain; charset=utf-8")

    @app.errorhandler(404)
    def not_found(error):
        logging.getLogger("soundcork").warning("Route non gérée : %s %s", request.method, request.full_path)
        return {"detail": "Not Found"}, 404

    return app


def start_soundcork(port=8000):
    """Sert les enceintes sur leur propre port, dans un thread."""
    server = make_server("0.0.0.0", port, create_app(), threaded=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def list_devices(account):
    """Remplace la lecture du HTML de /admin/."""
    found = {}
    for device_id in datastore.list_devices(account):
        info = datastore.get_device_info(account, device_id)
        found[device_id.upper()] = {"ip": info.ip_address, "name": info.name, "product_code": info.product_code}
    return found
