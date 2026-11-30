# Réinitialiser une enceinte

## Configuration usine : 
```bash
echo "sys factorydefault" | timeout 2 nc -w <IP> 17000
```

## L'enceinte Wifi redémarre en mode serveur (voyant Wifi orange fixe)
Se connecter sur l'enceinte et entrer les codes Wifi
* Depuis un ordi portable ou smartphone en recherchant un AP Wifi **Bose SoundTouch Wi-Fi Network** 
	* Depuis l'appli Soundtouch
	* Depuis un navigateur

## Changer le compte installation 
```bash
~/sc_tools/tools/change_accountId.sh <SuffIP_SoundTouch> <1234567>
```

## Changer L'appartenance locale
```bash
~/sc_tools/tools/change_marge.sh <SuffIP_SoundTouch>
```

## SoundCork
```Navigator
http://<IPsoundcork>:8000/admin
```

## Finalisation
* Depuis l'appli sc_tools / Configuration
	* Changer le nom
	* Changer la langue
	* Changer quelques config (horloge, paramètres)

## Rooter l'enceinte (optionnel)
```bash
~/sc_tools/tools/rootST.sh <SuffIP_SoundTouch> -p # -p pour permanent
```
