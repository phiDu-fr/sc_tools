#!/bin/bash

SCRIPT_PATH=$(realpath "$0")
SCRIPT_DIR=$(dirname "$SCRIPT_PATH")

MUSIC_DIR="${SCRIPT_DIR}/mp3"
PLAYLIST="${SCRIPT_DIR}/mp3/playlist_du_jour.m3u"
TMP_PLAYLIST="/tmp/playlist_temp.m3u"
ALL_TRACKS_FILE="${SCRIPT_DIR}/mp3/.all_tracks.txt"
HISTORY_FILE="${SCRIPT_DIR}/mp3/.played_history.txt"
AVAILABLE_FILE="${SCRIPT_DIR}/mp3/.available_tracks.txt"
MORCEAUX=600

# Vérifier si le script est exécuté avec les droits administrateur (root)
if [ "$EUID" -ne 0 ]; then
  echo "❌ Erreur : Veuillez exécuter ce script avec sudo."
  exit 1
fi

echo "🛑 Arrêt de Minidlna et vidage du cache..."
docker compose -f /home/pi/sc_tools/docker-compose.yml stop local_dlna
rm -rf /home/pi/sc_tools/dlna_cache/cache/

echo "⏳ Analyse de la bibliothèque musicale..."
cd "$MUSIC_DIR"

# 1. Actualisation de la liste complète
find . -type f \( -iname '*.mp3' -o -iname '*.flac' -o -iname '*.m4a' -o -iname '*.ogg' \) -printf '%P\n' | sort > "$ALL_TRACKS_FILE"

TOTAL_TRACKS=$(wc -l < "$ALL_TRACKS_FILE")
if [ "$TOTAL_TRACKS" -eq 0 ]; then
  echo "❌ Erreur : Aucun fichier musical trouvé dans $MUSIC_DIR."
  exit 1
fi

if [ ! -f "$HISTORY_FILE" ]; then
  touch "$HISTORY_FILE"
fi

# 2. Isoler les morceaux non encore joués (résultat trié alphabétiquement par comm)
comm -23 "$ALL_TRACKS_FILE" <(sort -u "$HISTORY_FILE") > "$AVAILABLE_FILE"

# --- 1er ALÉATOIRE : Briser l'ordre alphabétique de comm en mélangeant tout le pool disponible ---
shuf "$AVAILABLE_FILE" -o "$AVAILABLE_FILE"

AVAILABLE_COUNT=$(wc -l < "$AVAILABLE_FILE")

# Si le stock de morceaux disponibles est insuffisant (< 600), réinitialisation du cycle
if [ "$AVAILABLE_COUNT" -lt "$MORCEAUX" ]; then
  echo "🔄 Fin du cycle d'écoute atteinte. Réinitialisation de l'historique et mélange complet..."
  > "$HISTORY_FILE"
  shuf "$ALL_TRACKS_FILE" > "$AVAILABLE_FILE"
  AVAILABLE_COUNT=$(wc -l < "$AVAILABLE_FILE")
fi

# Ajuster si la bibliothèque totale est inférieure à 600
if [ "$AVAILABLE_COUNT" -lt "$MORCEAUX" ]; then
  EFFECTIVE_MORCEAUX=$AVAILABLE_COUNT
  echo "⚠️ Attention : La bibliothèque ne contient que $EFFECTIVE_MORCEAUX titres disponibles."
else
  EFFECTIVE_MORCEAUX=$MORCEAUX
fi

echo "🎵 Tirage de $EFFECTIVE_MORCEAUX morceaux dans le pool brassé..."

# --- 2ème ALÉATOIRE : Piocher aléatoirement dans ce pool déjà mélangé ---
shuf -n "$EFFECTIVE_MORCEAUX" "$AVAILABLE_FILE" > "$TMP_PLAYLIST"

# Enregistrer ces morceaux dans l'historique
# cat "$TMP_PLAYLIST" >> "$HISTORY_FILE"

# Formater le fichier temporaire avec l'en-tête M3U
{
  echo "#EXTM3U"
  cat "$TMP_PLAYLIST"
} > "$TMP_PLAYLIST.formatted"
mv "$TMP_PLAYLIST.formatted" "$TMP_PLAYLIST"

echo "🔄 Écrasement silencieux de la playlist (Conservation de l'ID DLNA)..."
cat "$TMP_PLAYLIST" > "$PLAYLIST"

# Nettoyage
rm -f "$TMP_PLAYLIST" "$AVAILABLE_FILE"

docker compose -f /home/pi/sc_tools/docker-compose.yml start local_dlna
echo "⚙ Minidlna réindexe ses données..."

echo "♻️ Redémarrage des enceintes branchées..."
/home/pi/sc_tools/tools/rebootST.sh all

echo "✅ Terminé !"