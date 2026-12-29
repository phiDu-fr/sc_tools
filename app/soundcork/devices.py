"""Le strict nécessaire pour ajouter une enceinte inconnue (UPnP + port 8090)."""
import urllib.parse
import urllib.request

import upnpclient


def get_device_by_id(device_id):
    for device in upnpclient.discover():
        if "Bose SoundTouch" not in device.model_description:
            continue
        info = read_device_info(hostname_for_device(device))
        if f'deviceID="{device_id}"' in info:
            return device
    return None


def hostname_for_device(device):
    return urllib.parse.urlparse(device.location).hostname


def read_device_info(hostname):
    with urllib.request.urlopen(f"http://{hostname}:8090/info", timeout=5) as r:
        return r.read().decode()
