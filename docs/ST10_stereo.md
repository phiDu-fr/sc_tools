# Connectez ST10 à la paire stéréo

## Deux enceintes ST10 peuvent être connectés à une paire stéréo sans l'application BOSE ni le serveur BOSE.


### Prérequis
1. ```IP_LEFT=``` Notez l'adresse ip enceinte GAUCHE  	
2. ```IP_RIGHT=``` Notez l'adresse ip enceinte DROITE
3. ```DEVICE_LEFT=``` notez la valeur DeviceID de ```http://${IP_LEFT}:8090/info```  	
4. ```DEVICE_RIGHT=``` notez la valeur DeviceID de ```http://${IP_RIGHT}:8090/info```  	
5. ```GROUP_ID=``` donnez une référence au groupe stéréo sous le forme numérique ex: ```54321```
6. ```PAIR_NAME=``` donnez un nom au groupe stéréo

3 méthodes : 
----

### Procédure depuis un shell linux
- Crééer le contenu XML en changeant les variables de OUTPUT_FILE :
```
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
```

- Exécuter sur ip=$IP_LEFT et ip=$IP_RIGHT 
```
curl -s -X POST -H "Content-Type: application/xml" \
--data-binary "@${OUTPUT_FILE}" "http://${ip}:8090/addGroup"
```


### Procédure enceintes rootées
- Préparer les deux ST10 pour l'accès au telnet
- Sélectionnez l'enceinte qui jouera le canal stéréo GAUCHE, connectez-vous en tant que root.
- Passez au répertoire correct sur cette enceinte 

```Shell
nc ${IP_LEFT} 17000
cd /mnt/nv/BoseApp-Persistence/1/
```

- Voici un fichier GroupService.xml. Dans l'état normal (non apparié), cela a le contenu

```
<? xml version="1.0" encoding="UTF-8" ? > >
<groupe />
```

- Remplacez le contenu de ce fichier par :
```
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
</group>
```

- Sauvegarde du fichier et redémarrage de l'enceinte.
- Sélectionnez l'enceinte qui jouera le canal stéréo DROIT, connectez-vous en tant que root.
- Passez au répertoire correct sur cette enceinte.

```
cd /mnt/nv/BoseApp-Persistence/1/
```

- Voici un fichier GroupService.xml. Dans l'état normal (non apparié), cela a le contenu

```
<? xml version="1.0" encoding="UTF-8" ? > >
<groupe />
```

- Remplacez le contenu de ce fichier par :

```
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
```

> Attention: La seule différence avec le fichier sur l'enceinte GAUCHE l'ajout à DROITE de ```<status>GROUP_OK</status>```
- Sauvegarde du fichier et redémarrage de l'enceinte
- Les commandes de lecture ne sont alors envoyées qu'à la boîte maître, qui se synchronise automatiquement avec l'autre enceinte.

### Programme shell
- Tout simplement lancer la commande :
```
~/sc_tools/tools/ST10stereo.sh <IP_GAUCHE> <IP_DROITE> <NOM_PAIRE>
```
