# Installer Soundcork et les projets sc_xx sur un Raspberry (3B+ ou Zero 2 W mini)

*Pour pallier le shutdown Soundtouch du 6 mai 2026.*

**Note :** Le Raspberry Zero 2 W mini fonctionne très bien.

---

## Installation de base

#### Matériel :

- Raspberry Zero 2 W minimum, Raspberry Pi 3B+ conseillé
- Carte micro SD 16 Go minimum classe 10 ou SSD auto-alimenté interface USB
- Carte RJ45 dans le cas de branchement filaire
- Câble micro USB pour alimentation électrique, à brancher sur port USB de la box/routeur ou sur alimentation officielle Raspberry

#### Logiciel :

- Télécharger et installer sur PC [Raspberry Pi Imager](https://downloads.raspberrypi.com/imager/imager_latest.exe)
  - Appareil : Raspberry Pi 3
  - OS : Raspberry Pi OS (other)
    - Raspberry Pi OS Lite (64 bits)
  - Stockage : Carte SD
  - Nom d'hôte : vide
  - Utilisateur : pi ; mot de passe : pi

Puis :

- Installer sur PC Putty ou Kitty (mieux) [Lien KiTTY](https://github.com/cyd01/KiTTY/releases)
- Se connecter sur le Raspberry : ![](screenshot-KiTTY.jpg)
- Utilisateur : pi ; mot de passe : pi
- Si la connexion ne fonctionne pas :
  - Trouver l'adresse IP fournie par la Box ou le routeur du Raspberry en se connectant sur la Box ou routeur

Mettre à jour l'OS :

```
sudo apt update && sudo apt upgrade -y
```

### Installations des prérequis

- Paquets à installer :

```
sudo apt-get install \
avahi-daemon avahi-utils base-files base-passwd bash bash-completion binfmt-support bluez bluez-alsa-utils bluez-firmware \
bsdutils build-essential ca-certificates cifs-utils cloud-init console-setup coreutils cpio cron cron-daemon-common curl dash \
dhcpcd-base diffutils dmidecode \
dos2unix dosfstools e2fsprogs ed ethtool eyed3 fbset fdisk fdupes ffmpeg file findutils firmware-atheros \
firmware-brcm80211 firmware-libertas firmware-mediatek firmware-realtek flac gcc-14-base gdb git gnupg gpiod grep gzip hostname htop init \
init-system-helpers initramfs-tools iproute2 iputils-ping jdupes jq keyboard-configuration kmod kms++-utils less \
libxml2-dev libxslt1-dev zlib1g-dev \
login.defs logrotate logsave lsof lua5.1 luajit man-db manpages-dev mawk mkvtoolnix \
mount nano ncdu ncurses-base ncurses-bin net-tools netbase network-manager nfs-common nftables nmap ntfs-3g openssl \
openssl-provider-legacy \
p7zip-full passwd pciutils perl-base php-curl pi-bluetooth pipewire pipewire-audio pipewire-pulse pkg-config procps psmisc python-is-python3  \
python3 \
python3-full python3-gpiozero python3-libgpiod python3-pip python3-rpi-lgpio python3-smbus2 python3-spidev python3-venv \
rsync samba samba-common sed \
sensible-utils smbclient sqv ssh ssh-import-id strace sudo systemd systemd-sysv systemd-timesyncd sysvinit-utils tar tcpdump testdisk \
tmux tree tzdata udev udisks2 unzip usb-modeswitch usbutils userconf-pi util-linux v4l-utils vim-common vim-tiny wget whiptail wireless-tools wl-clipboard \
wpasupplicant xmlstarlet zip zlib1g zlib1g-dev -y
sudo apt-get autoremove --purge -y
```

- Installation de docker :

```
curl -fsSL https://get.docker.com -o get-docker.sh
sudo sh get-docker.sh
sudo usermod -aG docker $USER
newgrp docker
sudo tee /etc/docker/daemon.json > /dev/null << 'EOF'
{
  "dns": ["8.8.8.8", "1.1.1.1"]
}
EOF
sudo systemctl restart docker
```

- Alias :

```
tee $HOME/.bash_aliases > /dev/null << 'EOF'
alias ll='ls -lah'
alias ...='cd ../..'
alias ..='cd ..'

alias py='source /home/pi/.venv/bin/activate && python3'
alias sauve='/home/pi/sc_tools/tools/sauve.sh'
alias up='sudo apt update && sudo apt upgrade -y && sudo apt autoremove -y'

alias dc='docker compose'
alias dps='docker ps -a'
alias dstat='docker stats --format "table {{.Name}}\t{{.CPUPerc}}\t{{.MemUsage}}"'
alias docker-compose='docker compose'

function d_up() {
    docker compose down "$1"
    sauve
    docker compose up -d "$1"
    docker compose logs -f "$1"
}

function d_rst() {
    docker compose stop "$1"
    sauve
    docker compose start "$1"
    docker compose logs -f "$1"
}

function dx {
    docker exec -it "$1" /bin/bash || docker exec -it "$1" /bin/sh
}

function sshST() {
    ssh -o HostKeyAlgorithms=ssh-rsa -o PubkeyAcceptedAlgorithms=ssh-rsa \
        -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null \
        -o BatchMode=yes -o ConnectTimeout=3 -o LogLevel=ERROR \
        "root@192.168.1.$1"
}

function rebuild_dlna_cache() {
    docker compose -f /home/pi/sc_tools/docker-compose.yml stop local_dlna
    sudo rm -rf /home/pi/sc_tools/dlna_cache/cache/
    docker compose -f /home/pi/sc_tools/docker-compose.yml start local_dlna
}

function sub_rebuild_cache() {
    docker compose -f /home/pi/sc_music/docker-compose.yml stop subsonic_backend
    sudo rm -rf /home/pi/sc_music/data/
    docker compose -f /home/pi/sc_music/docker-compose.yml start subsonic_backend
}
EOF

source $HOME/.bashrc
```

- Samba :

```
sudo cp /etc/samba/smb.conf /etc/samba/smb.conf.bak 2>/dev/null || true
sudo tee /etc/samba/smb.conf > /dev/null << 'EOF'
[global]
    deadtime = 15
    disable netbios = Yes
    disable spoolss = Yes
    dns proxy = No
    load printers = No
    logging = file
    map to guest = Never
    max log size = 1000
    printcap name = /dev/null
    security = USER
    server min protocol = SMB2
    server role = standalone server
    smb ports = 445
    socket options = TCP_NODELAY IPTOS_LOWDELAY
    idmap config * : backend = tdb
    posix locking = No
    printing = bsd
    strict locking = No
    use sendfile = Yes
    veto files = /.git/node_modules/.cache/

[pi]
    comment = Repertoire personnel pi
    path = /home/pi
    valid users = pi
    read only = No
    create mask = 0777
    directory mask = 0777
    force user = pi
    level2 oplocks = No
    oplocks = No

EOF

(echo "pi"; echo "pi") | sudo smbpasswd -s -a pi
sudo systemctl restart smbd
```

 Maintenant vous pouvez accéder au Raspberry à partir du partage windows \\raspberrypi\pi

### Installations des applications

- Pour le Raspberry Pi zero 2W :

```
curl -L -o swapRpiZero2.sh https://raw.githubusercontent.com/PhiDu-fr/sc_tools/HEAD/tools/swapRpiZero2.sh
sudo sh swapRpiZero2.sh
```

- Pour accéder aux enceintes rootées :

```
tee ~/.ssh/config  > /dev/null << 'EOF'
host 192.168.1.*
    HostKeyAlgorithms +ssh-rsa
    PubkeyAcceptedKeyTypes +ssh-rsa
EOF
```

- Installation environnement python :

```
python3 -m venv ~/.venv
source ~/.venv/bin/activate
pip install requests zeroconf musicbrainzngs mutagen websocket-client
source ~/.bashrc
```

- Configurations par défaut, à ce niveau :

```
curl -L -o init_config.sh https://raw.githubusercontent.com/PhiDu-fr/sc_tools/HEAD/tools/init_config.sh
sh init_config.sh
```

#### **Si tout s'est bien déroulé, doit indiquer :** Vous pouvez maintenant utiliser sc_tools depuis un navigateur connecté au réseau local (wifi ou filaire) à l'adresse

### http://XXX.XXX.XXX.XXX

- Recherche journalière de mise à jour (ajouter la ligne dans crontab) :

```
( crontab -l ; echo "0 3 * * * /home/pi/sc_tools/update/updater.sh" ) | crontab -
```

- Changer le nom du Raspberry en soundcork :

```
sudo raspi-config nonint do_hostname soundcork
```

---

- Arrêter wifi et BlueTooth :

```
echo "dtoverlay=disable-bt" | sudo tee -a /boot/firmware/config.txtecho "dtoverlay=disable-wifi" | sudo tee -a /boot/firmware/config.txtecho "Effectif au prochain démarrage"
```

- Modifier les configurations avec les adresses ip locales :

```
~/sc_tools/tools/change_cfg.sh~/sc_tools/tools/change_ip.sh
```

---

## Enceintes

- Il faut rooter au moins une enceinte :

```
~/sc_tools/tools/create_remote_services.sh
```

- Débranchez l'enceinte du secteur, attendez 2 mn, rebranchez, attendez 3 à 4mn.

**Elles doivent toutes être allumée et connectées au réseau (filaire ou wifi).**

- Configuration des enceintes :
  - Remplacer les serveurs Bose par soundcork local sur les enceintes
  - Création de la base de données soundcork
  - Vérification de la base de données soundcork **Bien lire le compte rendu final**

```
~/sc_tools/tools/change_marge.sh~/sc_tools/tools/create_data.sh~/sc_tools/tools/control_data.sh
```

- S'il y a plusieurs comptes, en choisir 1 (sous la forme 7654321 - soundcork y tient) :
  - Remplacer sur les enceintes pour qu'elles aient le même compte
  - Remplacer le compte propre à chaque site sur toutes les enceintes étrangères au compte choisi :

```
~/sc_tools/tools/change_accountId.sh
```

- Relancer création et vérification : jusqu'au message : **Toutes les enceintes utilisent le même margeAccountUUID** ~/sc_tools/tools/create_data.sh ~/sc_tools/tools/control_data.sh

### Quand tout est correct, un dossier /home/pi/soundcork/dataX est créé

- Renommer :

```
mv ~/soundcork/dataX ~/soundcork/data
```

---

## Lancement des applis

#### Mise en route sans soundcork-stockholm-app

**Pour Raspberry Zero 2 W (pas assez de RAM)**

```
cd ~/soundcorkdocker compose up -d --build  # -d pour l'avoir en deamondocker compose stop           # pour garder de la puissance pour la suitecd ~/sc_toolsdocker compose up -d --build cd ~/soundcorkdocker compose start
```

#### Mise en route avec soundcork-stockholm-app

```
cd ~/soundcorkdocker compose up -d --build  # -d pour l'avoir en deamondocker compose stop           # pour garder de la puissance pour la suitecd ~/sc_toolsdocker compose up -d --build docker compose stop           # pour garder de la puissance pour la suitecd ~/soundcork-stockholm-appcurl -o ~/soundcork-stockholm-app/stockholm_zip/stockholm.zip http://phd.dsmynas.net/sc_tools/stockholm.zipdocker compose -f docker-compose.yml -f docker-compose.build.yml up --build -d cd ~/soundcorkdocker compose startcd ~/sc_toolsdocker compose start~/sc_tools/tools/docker_menage.sh
```

---

## Utilisation

Maintenant tout est prêt le Raspberry doit tourner en permanence.

- Sur un navigateur :
  - Etat des enceintes : [http://soundcork:8000/admin](http://soundcork:8000/admin)
  - MiniApp pour faire des manips simples : [http://soundcork:8000](http://soundcork:8000/)
  - L'appli Bose SoundTouch complète : [http://soundcork:8088](http://soundcork:8088/)
  - Télécommande globale : [http://soundcork](http://soundcork/)

**Conseil :** Utilisez [http://soundcork](http://soundcork/) il y a les liens vers les autres applis dans le menu "Administration".

---

## Conseils & Dépannage

- **Sur la box ou routeur :**
  - Dans DHCP, fixer en permanent l'adresse IP du Raspberry.
  - Dans DNS, fixer le nom soundcork.

### En cas de déménagement ou changement de box routeur

- Si le préfixe IP n'a pas bougé : Juste refaire la manip en mettant bien l'IP que possédait le Raspberry.
- Si le préfixe IP a bougé :
  - Remplacer les serveurs Bose : ~/sc_tools/tools/change_marge.sh
  - Recréer DB : ~/sc_tools/tools/create_data.sh
  - Vérifier DB : ~/sc_tools/tools/control_data.sh
  - Adapter IP : ~/sc_tools/change_cfg.sh et ~/sc_tools/change_ip.sh

### Ajout d'une nouvelle enceinte

- La rentrer dans l'ensemble
  - Réinitialisation usine : voir documention ou Vol- et 1 (quand elle munie d'un panel)
  - Connexion au réseau : voir documention (wifi ou filaire)
  - Trouver l'IP de l'enceinte : ~/sc_tools/tools/discoverST.sh
  - Change le compte du site : ~/sc_tools/tools/change_accountId.sh
  - Remplacer les serveurs Bose : ~/sc_tools/tools/change_marge.sh
  - Intégrer à soundcork : [http:/soundcork:8000/admin](http://soundcork:8000/admin) sur navigateur, suivre les indications

---

# Sources et autres infos

### changer le serveur cloud

Sur une console Raspberry :

```
nc <192.168.1.Ip_Enceinte> 17000sys configuration bmxRegistryUrl http://192.168.1.116:8000/bmx/registry/v1/servicessys configuration bmxRegistryUrl http://192.168.1.116:8000/bmx/registry/v1/servicessys configuration statsServerUrl http://192.168.1.116:8000sys configuration margeServerUrl http://192.168.1.116:8000/margesys configuration swUpdateUrl http://192.168.1.116:8000/updates/soundtouchenvswitch boseurls set http://192.168.1.116:8000/marge http://192.168.1.116:8000/updates/soundtouchgetpdo CurrentSystemConfiguration
```

*Il faut taper la première commande 2 fois pour que l'enceinte écoute ;)*

- Changer le AccountID (margeAccountUUID) :

```
nc <192.168.1.Ip_Enceinte> 17000envswitch AccountId getenvswitch AccountId set 5476586sys reboot
```

- Rebooter à distance une enceinte rootée ou non :

```
echo "sys reboot" | nc 192.168.1.25 17000
```

### Rooter une enceinte, méthode logicielle :

- 1- Choisir une enceinte :

```
~/sc-tools/tools/discoverST -b
```

- 2- rooter l'enceinte choisie (ne fonctionne pas sur les portables génération 1) :

```
~/sc-tools/tools/rootST.sh ??  #suffixe de l'adresse IP (ex: 65)~/sc-tools/tools/rebootST.sh ??  # (ex: 65)
```

- 3- [Reprendre](#Cdata) la procédure :

## Installation de tailscale (vpn) :

 Tailscale va créer un tunnel sécurisé direct entre votre smartphone et votre Raspberry Pi, sans que vous n'ayez à ouvrir le moindre port sur votre box.
 Voici comment mettre cela en place en quelques minutes.

### Étape 1 : Créer un compte Tailscale

 Avant de toucher aux appareils, allez sur le site officiel [tailscale.com](tailscale.com) depuis votre ordinateur et créez un compte gratuit (vous pouvez utiliser un compte Google, Microsoft, Apple ou GitHub pour vous connecter facilement).

### Étape 2 : Installer Tailscale sur le Raspberry Pi

 Retournez sur le terminal de votre Raspberry Pi (via SSH) et exécutez la commande d'installation officielle :

```
curl -fsSL https://tailscale.com/install.sh | sh
```

 Le script va détecter que vous êtes sur un système basé sur Debian/Raspbian et installer les bons paquets.

 Une fois l'installation terminée, démarrez le service avec cette commande :

```
sudo tailscale up
```

 Que va-t-il se passer ?
 Le terminal va afficher une longue URL (un lien web).
 1. Copiez ce lien et collez-le dans le navigateur de votre PC.
 2. Connectez-vous avec le compte Tailscale que vous venez de créer.
 3. Cliquez sur "Connect" ou "Authorize".
 Votre Raspberry Pi est maintenant intégré à votre réseau privé virtuel !

### Étape 3 : Récupérer l'adresse IP "magique"

 Toujours sur le Raspberry Pi, tapez la commande suivante :

```
tailscale ip -4
```

 Cela va vous renvoyer une adresse IP (qui commence généralement par `100.x.x.x`). Notez précieusement cette adresse IP.
 Désormais, tant que Tailscale est actif, c'est cette adresse que vous utiliserez pour communiquer avec votre Raspberry Pi depuis n'importe où dans le monde, comme s'il était dans votre poche.

### Étape 4 : Configurer le smartphone Android

 1. Prenez votre smartphone et allez sur le **Google Play Store**.
 2. Cherchez et installez l'application **Tailscale**.
 3. Ouvrez l'application et connectez-vous avec le **même compte** que celui utilisé à l'étape 1.
 4. Vous verrez apparaître votre Raspberry Pi dans la liste des appareils de l'application.
 5. Basculez l'interrupteur en haut à gauche pour activer Tailscale (Android vous demandera l'autorisation d'activer une connexion VPN, acceptez).

 Vous verrez alors une petite icône de clé (ou de bouclier) dans la barre de notifications de votre téléphone, indiquant que vous êtes connecté à votre réseau privé.

### Étape 5 : Connecter votre application musicale en 4G

 Maintenant que le lien est établi, il suffit de configurer votre application cliente (comme Symfonium ou DSub) :
 1. Désactivez le Wi-Fi de votre téléphone pour être en 4G/5G.
 2. Ouvrez votre application musicale et allez dans l'ajout de serveur (type Subsonic/Navidrome).
 3. Dans le champ "Adresse du serveur" (ou URL), entrez : `http://VOTRE_IP_TAILSCALE:4533` (remplacez par l'adresse IP en `100.x.x.x` notée à l'étape 3).
 4. Entrez vos identifiants Navidrome (créés lors du premier lancement de Navidrome).

 Et voilà ! Votre application va se connecter à votre Raspberry Pi de manière totalement sécurisée et chiffrée, que vous soyez dans le bus, au travail, ou à l'autre bout du monde.

 Petite astuce : Pensez à laisser l'application Tailscale tourner en arrière-plan sur votre téléphone (ou lancez-la simplement avant de vouloir écouter votre musique en extérieur).
