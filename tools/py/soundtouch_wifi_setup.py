#!/usr/bin/env python3
"""
Configuration Wi-Fi d'une enceinte Bose SoundTouch en mode configuration (AP)
depuis Debian 13 (Trixie).

Usage :
  # Cas 1 : Ta machine Trixie est déjà connectée au Wi-Fi de l'enceinte (AP)
  python3 soundtouch_wifi_setup.py --ssid "MonWiFi" --password "MonMotDePasse"

  # Cas 2 : Demander à NetworkManager (nmcli) de joindre l'AP Bose automatiquement
  python3 soundtouch_wifi_setup.py --auto-ap --wifi-iface wlan0 --ssid "MonWiFi" --password "MonMotDePasse"

  # Avec scan préalable, renommage et appel final sur /setup
  python3 soundtouch_wifi_setup.py --ssid "MonWiFi" --password "MonMotDePasse" \
      --scan --name "Salon ST10" --finalize-setup
"""

from __future__ import annotations

import argparse
import subprocess
import sys
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from xml.sax.saxutils import escape, quoteattr


DEFAULT_AP_IP = "192.0.2.1"
DEFAULT_API_PORT = 8090


@dataclass
class SetupConfig:
    host: str
    port: int
    ssid: str
    password: str
    security_type: str
    speaker_name: str | None
    do_scan: bool
    finalize_setup: bool
    timeout: float


def run_cmd(args: list[str], check: bool = True) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        args,
        text=True,
        capture_output=True,
        check=check,
    )


def connect_bose_ap_nmcli(iface: str, retries: int = 8, delay: float = 2.0) -> bool:
    """Scan et connecte l'interface Wi-Fi via nmcli au SSID commençant par Bose."""
    print(f"[NMCLI] Scan Wi-Fi sur {iface}...")
    try:
        run_cmd(["nmcli", "device", "wifi", "rescan", "ifname", iface], check=False)
        time.sleep(1.5)
        res = run_cmd(["nmcli", "-t", "-f", "SSID,SIGNAL,SECURITY", "device", "wifi", "list", "ifname", iface])
    except FileNotFoundError:
        print("[ERREUR] 'nmcli' introuvable. Installe network-manager ou connecte-toi manuellement au réseau Bose.", file=sys.stderr)
        return False
    except subprocess.CalledProcessError as exc:
        print(f"[ERREUR] Échec du scan nmcli : {exc.stderr.strip()}", file=sys.stderr)
        return False

    bose_ssids: list[tuple[str, int]] = []
    for line in res.stdout.splitlines():
        parts = line.split(":")
        if len(parts) >= 2:
            ssid = parts[0].strip()
            if ssid.lower().startswith("bose"):
                try:
                    sig = int(parts[1])
                except ValueError:
                    sig = 0
                bose_ssids.append((ssid, sig))

    if not bose_ssids:
        print("[ERREUR] Aucun SSID 'Bose...' détecté. Vérifie que l'enceinte est bien en mode configuration (voyant ambre fixe).")
        return False

    bose_ssids.sort(key=lambda item: item[1], reverse=True)
    target_ssid = bose_ssids[0][0]
    print(f"[NMCLI] Connexion à l'AP '{target_ssid}' sur {iface}...")

    for attempt in range(1, retries + 1):
        try:
            run_cmd(["nmcli", "device", "wifi", "connect", target_ssid, "ifname", iface])
            print(f"[OK] Connecté à '{target_ssid}'.")
            return True
        except subprocess.CalledProcessError as exc:
            msg = (exc.stderr or exc.stdout or "").strip()
            print(f"[TENTATIVE {attempt}/{retries}] Échec de connexion à '{target_ssid}' : {msg}")
            time.sleep(delay)

    return False


def http_request(
    url: str,
    method: str = "GET",
    body: str | None = None,
    timeout: float = 10.0,
) -> tuple[int, str]:
    headers = {
        "Accept": "application/xml, text/xml, */*",
        "User-Agent": "TrixieSoundTouchSetup/1.0",
    }
    data: bytes | None = None
    if body is not None:
        data = body.encode("utf-8")
        headers["Content-Type"] = "text/xml; charset=utf-8"

    req = urllib.request.Request(url=url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            return resp.status, raw
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace")
        return exc.code, raw
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Erreur réseau sur {url} : {exc.reason}") from exc


def inspect_speaker(base_url: str, timeout: float) -> None:
    """Récupère /info pour afficher le modèle, l'ID et le type de réseau."""
    status, payload = http_request(f"{base_url}/info", method="GET", timeout=timeout)
    print(f"[INFO] HTTP {status}")
    if status != 200 or not payload.strip():
        print(payload.strip())
        return

    try:
        root = ET.fromstring(payload)
        name = root.findtext("name") or "?"
        device_id = root.attrib.get("deviceID", "?")
        model = root.findtext("type") or "?"
        print(f"[ENCEINTE] Nom='{name}' | Modèle='{model}' | DeviceID='{device_id}'")
        for net in root.findall("networkInfo"):
            print(
                f"  - Interface={net.attrib.get('type', '?')} "
                f"MAC={net.attrib.get('macAddress', '?')} "
                f"IP={net.findtext('ipAddress') or 'aucune'}"
            )
    except ET.ParseError:
        print(payload.strip())


def run_site_survey(base_url: str, timeout: float) -> None:
    """Lance /performWirelessSiteSurvey et affiche les SSID détectés."""
    print("[SCAN] Lancement de /performWirelessSiteSurvey...")
    status, payload = http_request(
        f"{base_url}/performWirelessSiteSurvey",
        method="POST",
        body="",
        timeout=max(timeout, 15.0),
    )
    print(f"[SCAN] HTTP {status}")
    if not payload.strip():
        return
    try:
        root = ET.fromstring(payload)
        aps = root.findall(".//ap") or root.findall(".//network") or root.findall(".//wirelessNetwork")
        if aps:
            for ap in aps:
                ssid = ap.attrib.get("ssid") or ap.findtext("ssid") or "?"
                rssi = ap.attrib.get("rssi") or ap.attrib.get("signal") or ap.findtext("rssi") or "?"
                enc = ap.attrib.get("encryption") or ap.attrib.get("security") or ap.findtext("encryption") or "?"
                print(f"  - SSID='{ssid}' | Signal={rssi} | Sécurité={enc}")
        else:
            print(payload.strip())
    except ET.ParseError:
        print(payload.strip())


def build_wireless_profile_xml(ssid: str, password: str, security_type: str) -> str:
    """
    Construit le payload XML pour /addWirelessProfile.
    Pour un réseau ouvert, le mot de passe est vide et securityType='open' ou 'none'.
    """
    sec = security_type.strip().lower()
    if sec in ("open", "none"):
        return (
            '<?xml version="1.0" encoding="UTF-8" ?>'
            f"<profile ssid={quoteattr(ssid)} securityType={quoteattr(sec)} />"
        )
    return (
        '<?xml version="1.0" encoding="UTF-8" ?>'
        f"<profile ssid={quoteattr(ssid)} password={quoteattr(password)} securityType={quoteattr(security_type)} />"
    )


def add_wireless_profile(cfg: SetupConfig, base_url: str) -> bool:
    xml_body = build_wireless_profile_xml(cfg.ssid, cfg.password, cfg.security_type)
    print(f"[WIFI] Envoi du profil SSID='{cfg.ssid}' vers {base_url}/addWirelessProfile ...")
    status, payload = http_request(
        f"{base_url}/addWirelessProfile",
        method="POST",
        body=xml_body,
        timeout=max(cfg.timeout, 15.0),
    )
    print(f"[WIFI] Réponse HTTP {status}")
    if payload.strip():
        print(payload.strip())

    if 200 <= status < 300:
        return True
    return False


def set_speaker_name(base_url: str, speaker_name: str, timeout: float) -> None:
    print(f"[NOM] Définition du nom '{speaker_name}' via /name...")
    body = f"<name>{escape(speaker_name)}</name>"
    status, payload = http_request(f"{base_url}/name", method="POST", body=body, timeout=timeout)
    print(f"[NOM] HTTP {status}")
    if payload.strip():
        print(payload.strip())


def finalize_setup_mode(base_url: str, timeout: float) -> None:
    print("[SETUP] Appel de /setup pour clore la configuration...")
    status, payload = http_request(f"{base_url}/setup", method="POST", body="", timeout=timeout)
    print(f"[SETUP] HTTP {status}")
    if payload.strip():
        print(payload.strip())


def parse_args() -> SetupConfig:
    parser = argparse.ArgumentParser(
        description="Configure le Wi-Fi d'une enceinte Bose SoundTouch en mode configuration depuis Debian Trixie."
    )
    parser.add_argument("--host", default=DEFAULT_AP_IP, help=f"IP de l'enceinte en mode AP (défaut : {DEFAULT_AP_IP})")
    parser.add_argument("--port", type=int, default=DEFAULT_API_PORT, help=f"Port HTTP API (défaut : {DEFAULT_API_PORT})")
    parser.add_argument("--ssid", required=True, help="Nom (SSID) du réseau Wi-Fi cible")
    parser.add_argument("--password", default="", help="Mot de passe / clé Wi-Fi (vide si réseau ouvert)")
    parser.add_argument(
        "--security",
        default="WPA2PSK",
        help="Type de sécurité (ex. WPA2PSK, WPA, WEP, open ; défaut : WPA2PSK)",
    )
    parser.add_argument("--name", default=None, help="Nom optionnel à appliquer via POST /name")
    parser.add_argument("--scan", action="store_true", help="Exécute un scan Wi-Fi (/performWirelessSiteSurvey) avant l'ajout")
    parser.add_argument(
        "--finalize-setup",
        action="store_true",
        help="Envoie une requête sur /setup après l'ajout du profil (selon modèle/firmware)",
    )
    parser.add_argument(
        "--auto-ap",
        action="store_true",
        help="Utilise nmcli pour scanner et joindre automatiquement l'AP Bose avant configuration",
    )
    parser.add_argument("--wifi-iface", default="wlan0", help="Interface Wi-Fi utilisée avec --auto-ap (défaut : wlan0)")
    parser.add_argument("--timeout", type=float, default=10.0, help="Timeout HTTP en secondes (défaut : 10.0)")

    args = parser.parse_args()
    return SetupConfig(
        host=args.host,
        port=args.port,
        ssid=args.ssid,
        password=args.password,
        security_type=args.security,
        speaker_name=args.name,
        do_scan=args.scan,
        finalize_setup=args.finalize_setup,
        timeout=args.timeout,
    )


def main() -> int:
    cfg = parse_args()

    # On récupère --auto-ap et --wifi-iface via un second parse léger pour garder SetupConfig propre
    raw_parser = argparse.ArgumentParser(add_help=False)
    raw_parser.add_argument("--auto-ap", action="store_true")
    raw_parser.add_argument("--wifi-iface", default="wlan0")
    raw_args, _ = raw_parser.parse_known_args()

    if raw_args.auto_ap:
        if not connect_bose_ap_nmcli(raw_args.wifi_iface):
            return 1

    base_url = f"http://{cfg.host}:{cfg.port}"

    try:
        inspect_speaker(base_url, cfg.timeout)
        if cfg.do_scan:
            run_site_survey(base_url, cfg.timeout)

        ok = add_wireless_profile(cfg, base_url)
        if not ok:
            print("[ERREUR] L'ajout du profil Wi-Fi a retourné un statut non-2xx.", file=sys.stderr)
            return 2

        if cfg.speaker_name:
            set_speaker_name(base_url, cfg.speaker_name, cfg.timeout)

        if cfg.finalize_setup:
            finalize_setup_mode(base_url, cfg.timeout)

        print(
            "\n[TERMINÉ] Profil envoyé. L'enceinte quitte généralement le mode AP et rejoint le réseau "
            "cible en 15 à 30 secondes ; reconnecte ta machine Trixie à ton réseau local pour retrouver l'IP de l'enceinte."
        )
        return 0
    except RuntimeError as exc:
        print(f"[ERREUR] {exc}", file=sys.stderr)
        return 3


if __name__ == "__main__":
    sys.exit(main())