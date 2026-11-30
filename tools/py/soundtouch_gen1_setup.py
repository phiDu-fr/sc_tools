#!/usr/bin/env python3
"""
Configuration Wi-Fi d'une Bose SoundTouch Portable (1re génération) en mode AP
depuis Debian 13 (Trixie).

Cas filaire (sans Wi-Fi configuré sur Trixie) :
- Si Trixie n'a aucune carte Wi-Fi, elle ne peut pas joindre l'AP local de l'enceinte
  (192.168.1.1) si le câble Ethernet mène à la box (qui occupe déjà 192.168.1.1).
- Si une carte Wi-Fi existe mais n'est pas connectée, utilise --auto-connect et
  --pause-iface <iface_filaire> pour joindre "Bose SoundTouch Wi-Fi Network".

Usage :
  # Vérifier l'état réseau et tester /setup/index.asp sans modifier la table de routage :
  python3 soundtouch_gen1_setup.py --skip-route --inspect-only

  # Si une carte Wi-Fi est présente sur Trixie : couper le filaire, joindre l'AP Bose et configurer :
  sudo python3 soundtouch_gen1_setup.py --pause-iface eth0 --auto-connect \
      --ssid "SFR_4308" --password "2vyr99nzct6hku82byyt"
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from html.parser import HTMLParser
from xml.sax.saxutils import quoteattr


GATEWAY_IP = "192.168.1.1"
SETUP_PATH = "/setup/index.asp"
API_PORT = 8090


@dataclass
class FormInfo:
    action: str
    method: str
    inputs: dict[str, str]


class SetupFormParser(HTMLParser):
    """Extrait les balises <form>, <input>, <select> et <option> de /setup/index.asp."""

    def __init__(self) -> None:
        super().__init__()
        self.forms: list[FormInfo] = []
        self._current: FormInfo | None = None
        self._current_select: str | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr_map = {k.lower(): (v or "") for k, v in attrs}
        t = tag.lower()
        if t == "form":
            self._current = FormInfo(
                action=attr_map.get("action", ""),
                method=(attr_map.get("method") or "GET").upper(),
                inputs={},
            )
            self.forms.append(self._current)
        elif t == "input" and self._current is not None:
            name = attr_map.get("name") or attr_map.get("id")
            if name:
                self._current.inputs[name] = attr_map.get("value", "")
        elif t == "select" and self._current is not None:
            name = attr_map.get("name") or attr_map.get("id")
            if name:
                self._current_select = name
                self._current.inputs.setdefault(name, "")
        elif t == "option" and self._current is not None and self._current_select:
            if "selected" in attr_map:
                self._current.inputs[self._current_select] = attr_map.get("value", "")

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t == "form":
            self._current = None
        elif t == "select":
            self._current_select = None


def run_cmd(args: list[str], check: bool = True) -> subprocess.CompletedProcess[str]:
    return subprocess.run(args, text=True, capture_output=True, check=check)


def list_interfaces() -> list[str]:
    res = run_cmd(["ip", "-o", "link", "show"], check=False)
    names: list[str] = []
    for line in res.stdout.splitlines():
        parts = line.split(":", 2)
        if len(parts) >= 2:
            ifname = parts[1].strip().split("@", 1)[0]
            if ifname and ifname != "lo":
                names.append(ifname)
    return names


def find_wifi_interface(requested: str | None) -> str | None:
    """Retourne l'interface Wi-Fi si disponible, ou None si aucune interface Wi-Fi n'est présente."""
    all_ifaces = list_interfaces()
    if requested and requested in all_ifaces:
        return requested

    wifi_candidates = [name for name in all_ifaces if name.startswith("wl")]
    if wifi_candidates:
        return wifi_candidates[0]
    return None


def pause_interface(iface: str) -> bool:
    if iface not in list_interfaces():
        print(f"[WARN] Interface à mettre en pause '{iface}' introuvable, ignorée.")
        return False
    print(f"[RESEAU] Mise en pause temporaire de {iface}...")
    run_cmd(["ip", "link", "set", "dev", iface, "down"])
    return True


def resume_interface(iface: str) -> None:
    print(f"[RESEAU] Réactivation de {iface}...")
    run_cmd(["ip", "link", "set", "dev", iface, "up"], check=False)


def get_ipv4_addresses(iface: str) -> list[str]:
    res = run_cmd(["ip", "-4", "-o", "addr", "show", "dev", iface], check=False)
    ips: list[str] = []
    for line in res.stdout.splitlines():
        m = re.search(r"\binet\s+([0-9.]+)/(\d+)", line)
        if m:
            ips.append(f"{m.group(1)}/{m.group(2)}")
    return ips


def get_active_wifi_ssid(iface: str) -> str | None:
    res = run_cmd(["nmcli", "-t", "-f", "ACTIVE,SSID", "device", "wifi", "list", "ifname", iface], check=False)
    for line in res.stdout.splitlines():
        if line.startswith("yes:"):
            return line.split(":", 1)[1].strip()
    return None


def inspect_network_state(wifi_iface: str | None, target_ip: str) -> None:
    all_ifaces = list_interfaces()
    print(f"[RESEAU] Interfaces détectées (hors lo) : {all_ifaces}")
    if wifi_iface:
        ips = get_ipv4_addresses(wifi_iface)
        ssid = get_active_wifi_ssid(wifi_iface)
        print(f"[RESEAU] Interface Wi-Fi : {wifi_iface} | SSID actif : {ssid or 'aucun'} | IPv4 : {ips or ['aucune']}")
    else:
        print("[RESEAU] Aucune interface Wi-Fi présente sur cette machine (connexion filaire uniquement).")

    route_res = run_cmd(["ip", "route", "get", target_ip], check=False)
    msg = (route_res.stdout or route_res.stderr or "").strip()
    print(f"[ROUTE] Route actuelle vers {target_ip} : {msg or 'inconnue'}")


def ensure_gateway_route(iface: str, target_ip: str = GATEWAY_IP) -> None:
    print(f"[ROUTE] Configuration route {target_ip}/32 via {iface}...")
    res = run_cmd(["ip", "route", "replace", f"{target_ip}/32", "dev", iface], check=False)
    if res.returncode == 0:
        print(f"[ROUTE] Route {target_ip}/32 active sur {iface}.")
    else:
        err = (res.stderr or res.stdout or "").strip()
        print(f"[WARN] 'ip route replace' échoué (code {res.returncode}) : {err}")


def connect_ap_if_requested(iface: str, target_ssid: str) -> None:
    print(f"[NMCLI] Activation radio et connexion à '{target_ssid}' sur {iface}...")
    run_cmd(["nmcli", "radio", "wifi", "on"], check=False)
    run_cmd(["nmcli", "device", "wifi", "rescan", "ifname", iface], check=False)
    time.sleep(1.5)
    run_cmd(["nmcli", "device", "wifi", "connect", target_ssid, "ifname", iface])


def fetch_url(
    url: str,
    method: str = "GET",
    data_bytes: bytes | None = None,
    content_type: str | None = None,
    timeout: float = 10.0,
) -> tuple[int, str, str]:
    headers = {
        "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) SoundTouchGen1Setup/1.0",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    }
    if content_type:
        headers["Content-Type"] = content_type

    req = urllib.request.Request(url=url, data=data_bytes, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read().decode("utf-8", errors="replace")
            return resp.status, resp.geturl(), body
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        return exc.code, exc.geturl(), body
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Échec de connexion vers {url} : {exc.reason}") from exc


def looks_like_box_login(final_url: str, body: str) -> bool:
    low_url = final_url.lower()
    low_body = body.lower()
    return "/login" in low_url or "authentification" in low_body or "box -&nbsp;authentification" in low_body


def probe_api_8090(host: str, timeout: float = 4.0) -> None:
    url = f"http://{host}:{API_PORT}/info"
    try:
        code, _, body = fetch_url(url, method="GET", timeout=timeout)
        print(f"[API 8090] GET /info -> HTTP {code} ({len(body)} octets)")
        if code == 200 and body.strip():
            print(body.strip()[:600])
    except RuntimeError as exc:
        print(f"[API 8090] Non joignable sur /info ({exc})")


def inspect_setup_page(base_url: str, timeout: float) -> tuple[str, list[FormInfo]]:
    url = f"{base_url}{SETUP_PATH}"
    code, final_url, html_body = fetch_url(url, method="GET", timeout=timeout)
    print(f"[SETUP] GET {url} -> HTTP {code} (URL finale : {final_url})")

    if looks_like_box_login(final_url, html_body):
        raise RuntimeError(
            "192.168.1.1 répond avec l'authentification de ta box (et non l'enceinte SoundTouch). "
            "Comme cette machine est en filaire vers le LAN, elle ne voit pas l'AP 'Bose SoundTouch Wi-Fi Network' "
            "sauf si une interface Wi-Fi est connectée à cet AP et que le lien filaire vers la box est coupé."
        )

    if code != 200:
        raise RuntimeError(f"Impossible d'accéder à {url} (HTTP {code}). Réponse : {html_body[:300]}")

    parser = SetupFormParser()
    parser.feed(html_body)
    print(f"[SETUP] {len(parser.forms)} formulaire(s) détecté(s) dans {SETUP_PATH}.")
    for idx, form in enumerate(parser.forms):
        print(f"  - Formulaire #{idx} : method={form.method} action='{form.action}' champs={list(form.inputs.keys())}")
    return html_body, parser.forms


def pick_ssid_and_pass_keys(fields: dict[str, str]) -> tuple[str | None, str | None]:
    ssid_key: str | None = None
    pass_key: str | None = None

    for key in fields:
        low = key.lower()
        if ssid_key is None and ("ssid" in low or "network" in low or "essid" in low):
            ssid_key = key
        if pass_key is None and ("pass" in low or "key" in low or "psk" in low or "wep" in low or "pwd" in low):
            pass_key = key

    return ssid_key, pass_key


def submit_asp_setup(
    base_url: str,
    forms: list[FormInfo],
    ssid: str,
    password: str,
    security: str,
    timeout: float,
) -> bool:
    selected_form: FormInfo | None = None
    ssid_key: str | None = None
    pass_key: str | None = None

    for form in forms:
        sk, pk = pick_ssid_and_pass_keys(form.inputs)
        if sk is not None:
            selected_form = form
            ssid_key, pass_key = sk, pk
            break

    if selected_form is None:
        print("[WARN] Aucun champ SSID reconnu automatiquement dans les formulaires HTML.")
        return False

    payload = dict(selected_form.inputs)
    payload[ssid_key] = ssid  # type: ignore[index]
    if pass_key:
        payload[pass_key] = password

    for key, val in list(payload.items()):
        low = key.lower()
        if any(tok in low for tok in ("sec", "auth", "enc", "crypt")):
            if not val:
                payload[key] = security

    action_url = urllib.parse.urljoin(f"{base_url}{SETUP_PATH}", selected_form.action or SETUP_PATH)
    encoded = urllib.parse.urlencode(payload)

    print(f"[ENVOI] Soumission ({selected_form.method}) vers {action_url} avec champ SSID='{ssid_key}'...")
    if selected_form.method == "POST":
        code, final_url, resp_body = fetch_url(
            action_url,
            method="POST",
            data_bytes=encoded.encode("utf-8"),
            content_type="application/x-www-form-urlencoded",
            timeout=timeout,
        )
    else:
        sep = "&" if "?" in action_url else "?"
        get_url = f"{action_url}{sep}{encoded}"
        code, final_url, resp_body = fetch_url(get_url, method="GET", timeout=timeout)

    print(f"[REPONSE] HTTP {code} (URL finale : {final_url})")
    snippet = re.sub(r"\s+", " ", resp_body).strip()[:400]
    if snippet:
        print(f"[REPONSE] Extrait : {snippet}")

    return 200 <= code < 400


def fallback_add_wireless_profile(base_url: str, ssid: str, password: str, security: str, timeout: float) -> bool:
    xml_body = (
        '<?xml version="1.0" encoding="UTF-8" ?>'
        f"<profile ssid={quoteattr(ssid)} password={quoteattr(password)} securityType={quoteattr(security)} />"
    )
    for port in (None, API_PORT):
        target = f"{base_url}/addWirelessProfile" if port is None else f"http://{GATEWAY_IP}:{port}/addWirelessProfile"
        try:
            code, _, body = fetch_url(
                target,
                method="POST",
                data_bytes=xml_body.encode("utf-8"),
                content_type="text/xml; charset=utf-8",
                timeout=timeout,
            )
            print(f"[SECOURS] POST {target} -> HTTP {code}")
            if body.strip():
                print(body.strip()[:400])
            if 200 <= code < 300:
                return True
        except RuntimeError as exc:
            print(f"[SECOURS] {target} indisponible ({exc})")
    return False


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Configure le Wi-Fi d'une Bose SoundTouch Portable (1re gen) sur 192.168.1.1/setup/index.asp depuis Trixie."
    )
    parser.add_argument("--host", default=GATEWAY_IP, help=f"Adresse IP de l'enceinte en mode AP (défaut : {GATEWAY_IP})")
    parser.add_argument("--iface", default=None, help="Interface Wi-Fi (auto-détectée si présente)")
    parser.add_argument("--pause-iface", default=None, help="Interface à mettre temporairement DOWN (ex. eth0)")
    parser.add_argument("--skip-route", action="store_true", help="Ne modifie pas la table de routage")
    parser.add_argument("--auto-connect", action="store_true", help="Active et connecte l'interface Wi-Fi à l'AP Bose via nmcli")
    parser.add_argument("--ap-ssid", default="Bose SoundTouch Wi-Fi Network", help="SSID de l'AP SoundTouch")
    parser.add_argument("--ssid", default=None, help="SSID du réseau Wi-Fi cible")
    parser.add_argument("--password", default="", help="Mot de passe du réseau Wi-Fi cible")
    parser.add_argument("--security", default="WPA2PSK", help="Type de sécurité (défaut : WPA2PSK)")
    parser.add_argument("--inspect-only", action="store_true", help="Affiche la structure de /setup/index.asp sans envoyer de configuration")
    parser.add_argument("--timeout", type=float, default=10.0, help="Timeout HTTP en secondes (défaut : 10.0)")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    paused = False

    if not args.inspect_only and not args.ssid:
        print("[ERREUR] Spécifie --ssid (ou utilise --inspect-only pour examiner /setup/index.asp).", file=sys.stderr)
        return 2

    try:
        if args.pause_iface:
            paused = pause_interface(args.pause_iface)

        wifi_iface = find_wifi_interface(args.iface)

        if args.auto_connect:
            if not wifi_iface:
                raise RuntimeError("--auto-connect demandé mais aucune interface Wi-Fi n'a été trouvée sur la machine.")
            connect_ap_if_requested(wifi_iface, args.ap_ssid)

        inspect_network_state(wifi_iface, args.host)

        if wifi_iface:
            ips = get_ipv4_addresses(wifi_iface)
            if not ips:
                raise RuntimeError(
                    f"L'interface Wi-Fi '{wifi_iface}' n'a pas d'adresse IPv4. "
                    f"Ajoute --auto-connect ou connecte-la au SSID '{args.ap_ssid}'."
                )
            if not args.skip_route:
                ensure_gateway_route(wifi_iface, args.host)
        else:
            print(
                "[INFO] Pas d'interface Wi-Fi locale : l'accès à 192.168.1.1 ne peut atteindre l'enceinte "
                "que si 192.168.1.1 est routé vers l'AP Bose (et non vers ta box)."
            )

        base_url = f"http://{args.host}"
        probe_api_8090(args.host, timeout=min(args.timeout, 4.0))
        html_body, forms = inspect_setup_page(base_url, timeout=args.timeout)

        if args.inspect_only:
            print("\n--- Aperçu brut /setup/index.asp (2000 premiers caractères) ---")
            print(html_body[:2000])
            return 0

        assert args.ssid is not None
        ok = submit_asp_setup(
            base_url=base_url,
            forms=forms,
            ssid=args.ssid,
            password=args.password,
            security=args.security,
            timeout=args.timeout,
        )
        if not ok:
            ok = fallback_add_wireless_profile(
                base_url=base_url,
                ssid=args.ssid,
                password=args.password,
                security=args.security,
                timeout=args.timeout,
            )

        if not ok:
            print(
                "[ERREUR] Configuration non confirmée. Lance avec --inspect-only pour voir les noms exacts des champs ASP.",
                file=sys.stderr,
            )
            return 1

        print(
            "\n[OK] Configuration envoyée. La SoundTouch Portable 1re gen va quitter 'Bose SoundTouch Wi-Fi Network' "
            "et tenter de joindre ton réseau cible."
        )
        return 0

    except (RuntimeError, subprocess.CalledProcessError) as exc:
        print(f"[ERREUR] {exc}", file=sys.stderr)
        return 3
    finally:
        if paused and args.pause_iface:
            resume_interface(args.pause_iface)


if __name__ == "__main__":
    sys.exit(main())