import os


class Settings:
    """Configuration lue dans le .env de l'application."""

    def __init__(self):
        addr = os.environ.get("SC_MARGE_ADDR", "127.0.0.1")
        port = os.environ.get("SC_MARGE_PORT", "8000")
        self.base_url = f"http://{addr}:{port}"
        # chemin dans le conteneur (et non SC_SOUNDCORK_DB, chemin sur le Pi)
        self.data_dir = os.environ.get("SOUNDCORK_DATA_DIR", "/data")
