#!/bin/bash
# Script d'initialisation de la configuration SoundCork / sc_tools
# Première configuration d'une installation neuve (à lancer avec l'utilisateur pi, sans sudo)

# La documentation indique "sh init_config.sh" : on repasse sous bash ({1..254}, etc.)
[ -n "$BASH_VERSION" ] || exec bash "$0" "$@"

REPO_URL="https://github.com/phiDu-fr/sc_tools.git"
BASE_HOME="/home/pi"        # chemin utilisé par docker-compose.yml et les scripts de tools/
SC_DIR="$BASE_HOME/sc_tools"
DATA_DIR="$BASE_HOME/soundcork/data"
ENV_PRIVATE="$SC_DIR/.env.private"
ENV_FILE="$SC_DIR/.env"

erreur() { echo "[Erreur] $*" >&2; exit 1; }

# Remplace la valeur d'une clé du .env, ou ajoute la clé si elle est absente
set_env() {
    if grep -q "^$1=" "$ENV_FILE"; then
        sed -i "s|^$1=.*|$1=$2|" "$ENV_FILE"
    else
        printf '\n%s=%s\n' "$1" "$2" >> "$ENV_FILE"
    fi
}

echo "=+=+=+ Démarrage de la configuration de base +=+=+="

# ---------- 0. Vérification des prérequis ----------
echo "=== Vérification des prérequis ==="
[ "$(id -u)" -ne 0 ] || erreur "Ne pas lancer ce script avec sudo ni en root."
[ "$HOME" = "$BASE_HOME" ] || erreur "L'installation attend l'utilisateur pi (HOME=$BASE_HOME), HOME actuel : $HOME"

MANQUANTS=""
for cmd in git curl ip hostname xmlstarlet nc ssh docker; do
    command -v "$cmd" > /dev/null 2>&1 || MANQUANTS="$MANQUANTS $cmd"
done
[ -z "$MANQUANTS" ] || erreur "Commandes manquantes :$MANQUANTS (voir docs/SoundcorkSetup.md)"
docker compose version > /dev/null 2>&1 || erreur "Le plugin 'docker compose' est absent."
docker info > /dev/null 2>&1 || erreur "Docker inaccessible (service arrêté, ou pi absent du groupe docker)."
echo "[OK] Prérequis présents"

# ---------- 1. Dépôt ----------
echo "=== Clonage du dépôt ==="
if [ -d "$SC_DIR/.git" ]; then
    echo "[Info] $SC_DIR existe déjà, il est conservé."
else
    git clone "$REPO_URL" "$SC_DIR" || erreur "Échec du clonage de $REPO_URL"
fi

for f in docker-compose.yml Dockerfile requirements.txt app/app.py app/soundcork/server.py \
         tools/create_data.sh tools/control_data.sh tools/change_accountId.sh; do
    [ -f "$SC_DIR/$f" ] || erreur "Fichier absent du dépôt : $SC_DIR/$f"
done
echo "[OK] Fichiers de l'application présents"

# Créés ici pour que Docker ne les crée pas avec le propriétaire root
mkdir -p "$SC_DIR/Music/mp3" "$SC_DIR/Podcasts" "$SC_DIR/dlna_cache" "$SC_DIR/data" "$BASE_HOME/soundcork"

# ---------- 2. Adresse IP et interface ----------
ROUTE=$(ip route get 1.1.1.1 2>/dev/null)
ValeurIP=$(echo "$ROUTE" | awk 'NR==1{for(i=1;i<NF;i++) if($i=="src") print $(i+1)}')
INTERFACE=$(echo "$ROUTE" | awk 'NR==1{for(i=1;i<NF;i++) if($i=="dev") print $(i+1)}')
[ -n "$ValeurIP" ] || erreur "Impossible de déterminer l'IPV4 locale."
echo "[OK] IPV4 de la machine : $ValeurIP (interface $INTERFACE)"

# ---------- 3. Fichier .env ----------
if [ -f "$ENV_FILE" ]; then
    echo "[Info] $ENV_FILE existe déjà, il est conservé."
else
    [ -f "$ENV_PRIVATE" ] || erreur "Modèle absent : $ENV_PRIVATE"
    cp "$ENV_PRIVATE" "$ENV_FILE" || erreur "Impossible de créer $ENV_FILE"
    set_env DLNA_INTERFACE "$INTERFACE"
    echo "[OK] $ENV_FILE créé à partir de .env.private"
fi

# ---------- 4. Recherche d'une enceinte (port 8090) ----------
echo "[En cours] Balayage du réseau (port 8090)..."
SUBNET=$(echo "$ValeurIP" | cut -d. -f1-3)
TMP_DIR=$(mktemp -d)
trap 'rm -rf "$TMP_DIR"' EXIT

for i in {1..254}; do
    (
        RESP=$(curl -s --connect-timeout 1 -m 3 "http://${SUBNET}.${i}:8090/info" 2>/dev/null)
        UUID=$(echo "$RESP" | sed -n 's/.*<margeAccountUUID>\([^<]*\)<\/margeAccountUUID>.*/\1/p')
        [ -n "$UUID" ] && echo "${SUBNET}.${i} $UUID" > "$TMP_DIR/$i"
    ) &
done
wait

TROUVE=$(cat "$TMP_DIR"/* 2>/dev/null | head -n 1)
[ -n "$TROUVE" ] || erreur "Aucune enceinte avec un margeAccountUUID sur ${SUBNET}.1-254. Vérifier qu'elles sont allumées et sur le même réseau, puis relancer $0."
read -r FOUND_IP val_margeAccountUUID <<< "$TROUVE"
echo "[OK] Enceinte trouvée sur $FOUND_IP, margeAccountUUID : $val_margeAccountUUID"

set_env SC_MARGE_ADDR "$ValeurIP"

# ---------- 5. Base de données Soundcork ----------
echo "=== Création de la base de données Soundcork ==="
bash "$SC_DIR/tools/create_data.sh"
bash "$SC_DIR/tools/control_data.sh"
STATUS=$?

case $STATUS in
    0) ;;
    2)  echo "[AVERTISSEMENT] Plusieurs margeAccountUUID détectés."
        echo "Uniformiser avec $SC_DIR/tools/change_accountId.sh <SuffixeIP> <AccountId>, puis relancer $0."
        exit 2 ;;
    3)  erreur "Aucune enceinte enregistrée par create_data.sh. Vérifier le réseau puis relancer $0." ;;
    *)  erreur "control_data.sh s'est terminé avec le code $STATUS" ;;
esac

# Sans Sources.xml (enceinte non rootée), la base est inutilisable
if [ -z "$(find "${DATA_DIR}X" -name Sources.xml -size +0 -print -quit)" ]; then
    echo "[Erreur] Aucun Sources.xml récupéré : il faut d'abord donner l'accès SSH à une enceinte"
    echo "         ($SC_DIR/tools/rootST.sh <SuffixeIP> ou create_remote_services.sh), puis relancer $0."
    exit 1
fi

# L'ancienne base n'est écartée qu'une fois la nouvelle validée
if [ -e "$DATA_DIR" ]; then
    SAUVEGARDE="${DATA_DIR}.bak-$(date +%Y%m%d-%H%M%S)"
    mv "$DATA_DIR" "$SAUVEGARDE" || erreur "Impossible de sauvegarder $DATA_DIR (droits ?)"
    echo "[Info] Ancienne base sauvegardée dans $SAUVEGARDE"
fi
mv "${DATA_DIR}X" "$DATA_DIR" || erreur "Impossible de créer $DATA_DIR"
set_env SC_MARGE_ACCOUNT "$val_margeAccountUUID"
echo "[OK] Base de données créée : $DATA_DIR"

# ---------- 6. Conteneurs ----------
echo "=== Création des containers docker ==="
docker compose -f "$SC_DIR/docker-compose.yml" up -d --build || erreur "Échec du lancement des containers."

echo "=+=+=+ Fin de la configuration de base +=+=+="
echo "sc_tools est accessible depuis le réseau local à l'adresse  http://$ValeurIP"
if grep -q "^RF_TOKEN=blabla" "$ENV_FILE"; then
    echo "[À faire] Renseigner RF_TOKEN dans $ENV_FILE (podcasts Radio France)."
fi
exit 0
