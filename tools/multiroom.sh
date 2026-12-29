#!/bin/bash
set -u

# Création (et gestion) d'une zone multiroom SoundTouch sans limitation d'enceintes.
# Paramètres : <SUFFIX_MASTER> <SUFFIX_ESCLAVE_1> [SUFFIX_ESCLAVE_2 ...]
# Exemple    : ./multiroom.sh 65 82 49 161
# Préfixe    : SUBNET=192.168.1 ./multiroom.sh 65 82

# SUBNET="${SUBNET:-192.168.1}"
SUBNET=$(hostname -I | awk '{print $1}' | cut -d. -f1-3)
TIMEOUT="${TIMEOUT:-5}"
MODE="create"
DRY_RUN=0

usage() {
    cat <<EOF
Usage :
  $0 [options] <SUFFIX_MASTER> <SUFFIX_ESCLAVE_1> [SUFFIX_ESCLAVE_2 ...]
  $0 --status <SUFFIX_MASTER>
  $0 --remove <SUFFIX_MASTER> <SUFFIX_ESCLAVE_1> [SUFFIX_ESCLAVE_2 ...]

Options :
  -s, --subnet <PREFIX>   Préfixe réseau (défaut : ${SUBNET})
  -t, --timeout <SEC>     Timeout curl en secondes (défaut : ${TIMEOUT})
  -n, --dry-run           Affiche le XML et la commande curl sans envoyer
  --status                Affiche GET /getZone pour le master
  --remove                Retire un ou plusieurs esclaves via POST /removeZoneSlave
  -h, --help              Affiche cette aide
EOF
}

ARGS=()
while [ "$#" -gt 0 ]; do
    case "$1" in
        -s|--subnet)
            SUBNET="$2"
            shift 2
            ;;
        -t|--timeout)
            TIMEOUT="$2"
            shift 2
            ;;
        -n|--dry-run)
            DRY_RUN=1
            shift
            ;;
        --status)
            MODE="status"
            shift
            ;;
        --remove)
            MODE="remove"
            shift
            ;;
        -h|--help)
            usage
            exit 0
            ;;
        *)
            ARGS+=("$1")
            shift
            ;;
    esac
done

validate_suffix() {
    local s="$1"
    if ! [[ "$s" =~ ^[0-9]+$ ]] || [ "$s" -lt 1 ] || [ "$s" -gt 254 ]; then
        echo "Erreur : suffixe IP invalide '$s' (attendu : 1..254)." >&2
        exit 1
    fi
}

get_device_id() {
    local ip="$1"
    local xml id
    xml=$(curl -sf --max-time "$TIMEOUT" "http://${ip}:8090/info") || return 1
    id=$(echo "$xml" | grep -oP 'deviceID="\K[^"]+' | head -n1)
    if [ -z "$id" ]; then
        id=$(echo "$xml" | sed -n 's/.*<deviceID>\([^<]*\)<\/deviceID>.*/\1/p' | head -n1)
    fi
    [ -n "$id" ] || return 1
    echo "$id"
}

show_status() {
    local master_ip="$1"
    echo "État de la zone sur http://${master_ip}:8090/getZone ..."
    curl -s --max-time "$TIMEOUT" "http://${master_ip}:8090/getZone"
    echo
}

if [ "${#ARGS[@]}" -lt 1 ]; then
    usage
    exit 1
fi

MASTER_SUFFIX="${ARGS[0]}"
validate_suffix "$MASTER_SUFFIX"
MASTER_IP="${SUBNET}.${MASTER_SUFFIX}"

if [ "$MODE" = "status" ]; then
    show_status "$MASTER_IP"
    exit 0
fi

if [ "${#ARGS[@]}" -lt 2 ]; then
    echo "Erreur : indique au moins un suffixe d'enceinte esclave." >&2
    usage
    exit 1
fi

echo "Résolution du master ${MASTER_IP}..."
MASTER_ID=$(get_device_id "$MASTER_IP")
if [ -z "$MASTER_ID" ]; then
    echo "Erreur : impossible de récupérer le deviceID du master (${MASTER_IP})." >&2
    exit 1
fi
echo "MASTER : ${MASTER_IP} -> ${MASTER_ID}"

# Déduplication des suffixes esclaves en conservant l'ordre, en excluant le master
declare -A SEEN_SUFFIX=()
SLAVE_SUFFIXES=()
for s in "${ARGS[@]:1}"; do
    validate_suffix "$s"
    if [ "$s" = "$MASTER_SUFFIX" ]; then
        echo "Note : suffixe $s identique au master, ignoré dans la liste des esclaves."
        continue
    fi
    if [ -z "${SEEN_SUFFIX[$s]+x}" ]; then
        SEEN_SUFFIX["$s"]=1
        SLAVE_SUFFIXES+=("$s")
    fi
done

if [ "${#SLAVE_SUFFIXES[@]}" -eq 0 ]; then
    echo "Erreur : aucun esclave distinct du master." >&2
    exit 1
fi

SLAVE_MEMBERS=""
for s in "${SLAVE_SUFFIXES[@]}"; do
    slave_ip="${SUBNET}.${s}"
    slave_id=$(get_device_id "$slave_ip")
    if [ -z "$slave_id" ]; then
        echo "Erreur : impossible de récupérer le deviceID de l'esclave (${slave_ip})." >&2
        exit 1
    fi
    echo "SLAVE  : ${slave_ip} -> ${slave_id}"
    SLAVE_MEMBERS="${SLAVE_MEMBERS}<member ipaddress=\"${slave_ip}\">${slave_id}</member>"
done

if [ "$MODE" = "remove" ]; then
    for s in "${SLAVE_SUFFIXES[@]}"; do
        slave_ip="${SUBNET}.${s}"
        slave_id=$(get_device_id "$slave_ip")
        xml="<zone master=\"${MASTER_ID}\"><member ipaddress=\"${slave_ip}\">${slave_id}</member></zone>"
        echo "Retrait de ${slave_ip} (${slave_id}) via /removeZoneSlave..."
        if [ "$DRY_RUN" -eq 1 ]; then
            echo "curl -X POST \"http://${MASTER_IP}:8090/removeZoneSlave\" -H \"Content-Type: text/xml\" -d '${xml}'"
        else
            resp=$(curl -s --max-time "$TIMEOUT" -w "\n%{http_code}" -X POST \
                -H "Content-Type: text/xml" \
                -d "$xml" \
                "http://${MASTER_IP}:8090/removeZoneSlave")
            code=$(echo "$resp" | tail -n1)
            body=$(echo "$resp" | sed '$d')
            echo "HTTP ${code} : ${body}"
        fi
    done
    echo
    show_status "$MASTER_IP"
    exit 0
fi

# Mode création multiroom (/setZone)
ZONE_XML="<zone master=\"${MASTER_ID}\"><member ipaddress=\"${MASTER_IP}\">${MASTER_ID}</member>${SLAVE_MEMBERS}</zone>"

echo
echo "XML généré :"
echo "$ZONE_XML"
echo

if [ "$DRY_RUN" -eq 1 ]; then
    echo "Dry-run : curl -X POST \"http://${MASTER_IP}:8090/setZone\" -H \"Content-Type: text/xml\" -d '${ZONE_XML}'"
    exit 0
fi

RESP=$(curl -s --max-time "$TIMEOUT" -w "\n%{http_code}" -X POST \
    -H "Content-Type: text/xml" \
    -d "$ZONE_XML" \
    "http://${MASTER_IP}:8090/setZone")

HTTP_CODE=$(echo "$RESP" | tail -n1)
BODY=$(echo "$RESP" | sed '$d')

echo "HTTP code : ${HTTP_CODE}"
echo "Réponse   : ${BODY}"
echo

if [ "$HTTP_CODE" -lt 200 ] || [ "$HTTP_CODE" -ge 300 ]; then
    echo "Erreur : échec de la création de zone sur ${MASTER_IP}." >&2
    exit 1
fi

sleep 1
show_status "$MASTER_IP"