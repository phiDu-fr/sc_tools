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

<u>Puis :</u>

- Installer sur PC Putty ou Kitty (mieux) [Lien KiTTY](https://github.com/cyd01/KiTTY/releases)
- Se connecter sur le Raspberry : (Adresse IP, SSH port 22) puis OPEN
- Utilisateur : pi ; mot de passe : pi
- Si la connexion ne fonctionne pas :
  - Tenter l'adresse raspberrypi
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
rlwrap rsync samba samba-common sed \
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
alias sct='cd /home/pi/sc_tools'
alias scm='cd /home/pi/sc_music'
alias scv='cd /home/pi/sc_virtual'
alias sdk='cd /home/pi/soundcork'

alias py='source /home/pi/.venv/bin/activate && python3'
alias sauve='/home/pi/sc_tools/tools/sauve.sh'
alias up='sudo apt update && sudo apt upgrade -y && sudo apt autoremove -y'

alias dc='docker compose'
alias docker-compose='docker compose'
alias dps='docker ps -a'
alias dstat='docker stats --format "table {{.Name}}	{{.CPUPerc}}	{{.MemUsage}}"'

function tap() {
  rlwrap --history-filename ~/.tap_history nc 192.168.1.$1 17000
}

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

<u>Maintenant vous pouvez accéder au Raspberry à partir du partage windows \\raspberrypi\pi</u>

### Installations des applications

- Optimiser la mémoire du Raspberry Pi zero 2W :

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
  - **Toutes les enceintes doivent être branchées et raccordées au réseau local** (wifi ou filaire)
  - **Démonter les disques externes des sous-dossiers**
  - Ce script :
    - Configure les applis Soundcork et sc_tools
    - Si tout se passe bien, crée et démarre les containers docker
  - Bien suivre le compte rendu sur la console

```
curl -L -o init_config.sh https://raw.githubusercontent.com/PhiDu-fr/sc_tools/HEAD/tools/init_config.sh
sh init_config.sh
```

#### **Si tout s'est bien déroulé, doit indiquer :** Vous pouvez maintenant utiliser sc_tools depuis un navigateur connecté au réseau local (wifi ou filaire) à l'adresse

### http://XXX.XXX.XXX.XXX

### Options

- Changer le nom du Raspberry en "soundcork" :

```
sudo raspi-config nonint do_hostname soundcork
```

- Arrêter wifi et BlueTooth :

```
echo "dtoverlay=disable-bt" | sudo tee -a /boot/firmware/config.txt
echo "dtoverlay=disable-wifi" | sudo tee -a /boot/firmware/config.txt
echo "Effectif au prochain démarrage"
```

- Modifier les configurations des enceintes :

```
~/sc_tools/tools/change_marge        # Remplace les serveurs de Bose par ce serveur
~/sc_tools/tools/change_accountId.sh # Remplace le margeAccountUUID d'une enceinte
~/sc_tools/tools/rootST.sh           # Roote une enceinte (-p permanent) (-k sans récupérer le Source.xml)
# ou http://<AdresseIP du Raspberry>/diag.html
```

---

#### Sans oublier :

- Montage d'une source musicale sur le Raspberry
  - Dans `/etc/fstab` pat NFS, SAMBA, ...
  - Copier la commande `/home/pi/tools/sc_createM3u.sh` sur `/home/pi/sc_tools/Music/`
  - Création de la playlist journalière dans crontab (sudo) `00 4 * * * /home/pi/sc_tools/Music/sc_createM3u.sh >> /home/pi/.logs/createM3u.log 2>&1`
- Vérification avec toutes les enceintes allumées `http://<AdresseIP du Raspberry>/diag.html`
- Ajouter une relance journalière crontab `30 2 * * * docker compose -f /home/pi/sc_tools/docker-compose.yml restart`
- Création de la playlist du jour

```
sudo /home/pi/sc_tools/Music/sc_createM3u.sh
# Durée du traitement en fonction du contenu de la bibliothèque musicale ~ 1000 titres/minute
```
