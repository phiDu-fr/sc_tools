#!/bin/bash
set -u

# Crée un groupe stéréo de 2 enceintes SoundTouch 10.
# /mnt/nv/BoseApp-Persistence/1/GroupService.xml
# https://github.com/thlucas1/homeassistantcomponent_soundtouchplus/wiki/SoundTouch-WebServices-API#group---add-stereo-pair
# Autres commandes :
# http://192.168.1.161:8090/getGroup
# http://192.168.1.161:8090/removeGroup
# http://192.168.1.161:8090/updateGroup

if [ "$#" -ne 3 ]; then
    echo "  Usage : $0 <SUFFIX_IP_GAUCHE> <SUFFIX_IP_DROITE> <NOM_PAIRE>"
    echo "Example : $0 49 72 STEREO-ST10"
    exit 1
fi

SUBNET=$(hostname -I | awk '{print $1}' | cut -d. -f1-3)

IP_LEFT="$SUBNET.$1"
IP_RIGHT="$SUBNET.$2"
PAIR_NAME="$3"

get_device_id() {
    local ip="$1"
    curl -sf --max-time 5 "http://${ip}:8090/info" | grep -oP 'deviceID="\K[^"]+' | head -n1
}

check_group() {
    local ip="$1"
    echo "Vérification du groupe actif sur ${ip}:8090/getGroup..."
    local resp code body
    resp=$(curl -s --max-time 5 -w "\n%{http_code}" "http://${ip}:8090/getGroup")
    code=$(echo "$resp" | tail -n1)
    body=$(echo "$resp" | sed '$d')
    echo "HTTP code (getGroup ${ip}): ${code}"
    if [ -n "$body" ]; then
        echo "$body"
    fi
}

remove_group_preventive() {
    local ip="$1"
    echo "Suppression préventive sur http://${ip}:8090/removeGroup ..."
    local resp code body
    resp=$(curl -s --max-time 5 -w "\n%{http_code}" "http://${ip}:8090/removeGroup")
    code=$(echo "$resp" | tail -n1)
    body=$(echo "$resp" | sed '$d')
    echo "HTTP code (removeGroup ${ip}): ${code}"
    if [ -n "$body" ]; then
        echo "$body"
    fi
    sleep 1
}

echo "Récupération des deviceID..."

DEVICE_LEFT=$(get_device_id "$IP_LEFT")
DEVICE_RIGHT=$(get_device_id "$IP_RIGHT")

if [ -z "$DEVICE_LEFT" ]; then
    echo "Erreur : impossible de récupérer le deviceID de $IP_LEFT"
    exit 1
fi

if [ -z "$DEVICE_RIGHT" ]; then
    echo "Erreur : impossible de récupérer le deviceID de $IP_RIGHT"
    exit 1
fi

echo "LEFT  : $DEVICE_LEFT"
echo "RIGHT : $DEVICE_RIGHT"

# Nettoyage préventif des groupes existants
check_group "$IP_LEFT"
remove_group_preventive "$IP_LEFT"

if [ "$IP_RIGHT" != "$IP_LEFT" ]; then
    check_group "$IP_RIGHT"
    remove_group_preventive "$IP_RIGHT"
fi

# ID groupe 5NNNNNNN
GROUP_ID="5$(date +%s | tail -c7)"

# Nom de fichier sûr
SAFE_PAIR_NAME=$(echo "$PAIR_NAME" | tr -c '[:alnum:]_-' '_')
OUTPUT_FILE="group_${SAFE_PAIR_NAME}.xml"

echo "Génération du fichier XML..."

cat > "$OUTPUT_FILE" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<group id="$GROUP_ID">
   <name>${PAIR_NAME}</name>
   <masterDeviceId>${DEVICE_LEFT}</masterDeviceId>
   <roles>
       <groupRole>
           <deviceId>${DEVICE_LEFT}</deviceId>
           <role>LEFT</role>
           <ipAddress>${IP_LEFT}</ipAddress>
       </groupRole>
       <groupRole>
           <deviceId>${DEVICE_RIGHT}</deviceId>
           <role>RIGHT</role>
           <ipAddress>${IP_RIGHT}</ipAddress>
       </groupRole>
   </roles>
   <senderIPAddress>${IP_LEFT}</senderIPAddress>
   <status>GROUP_OK</status>
</group>
EOF

echo "Fichier généré : $OUTPUT_FILE"
echo

post_group() {
    local ip="$1"
    echo "Envoi vers http://${ip}:8090/addGroup"
    RESPONSE=$(curl -s --max-time 10 -w "\n%{http_code}" -X POST -H "Content-Type: application/xml" --data-binary "@${OUTPUT_FILE}" "http://${ip}:8090/addGroup")
    HTTP_CODE=$(echo "$RESPONSE" | tail -n1)
    BODY=$(echo "$RESPONSE" | sed '$d')
    echo "HTTP code: $HTTP_CODE"
    echo "Réponse serveur :"
    echo "-----------------------------------"
    echo "$BODY"
    echo "-----------------------------------"
    if [ "$HTTP_CODE" -ge 200 ] && [ "$HTTP_CODE" -lt 300 ]; then
        echo "Envoi vers $ip réussi."
        return 0
    else
        echo "Attention : envoi vers $ip a retourné le code $HTTP_CODE."
        return 1
    fi
}

# Envoi sur le maître (LEFT)
if ! post_group "$IP_LEFT"; then
    echo "Arrêt avant reboot : /addGroup sur ${IP_LEFT} a échoué."
    exit 1
fi

# Envoi sur l'esclave (RIGHT)
post_group "$IP_RIGHT"

echo "Attente de 10 secondes avant reboot..."
sleep 10

send_reboot() {
    local ip="$1"
    echo
    echo "Connexion à ${ip}:17000"
    {
        echo "sys reboot"
        sleep 1
        echo "quit"
    } | nc -w 3 "$ip" 17000
    echo "Commande reboot envoyée à $ip"
}

send_reboot "$IP_LEFT"
send_reboot "$IP_RIGHT"

echo
echo "Terminé."