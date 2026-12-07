# Enregistre le protocole "stfolder:" pour l'utilisateur courant (sans droits administrateur).
# Un clic sur l'icône dossier de now.html ouvre alors l'Explorateur Windows dans le dossier du titre.
# À lancer une seule fois : clic droit > Exécuter avec PowerShell.

# Si : "impossible de charger le fichier install-folder-handler.ps1, car l’exécution de scripts est désactivée sur ce système."
# Executer les 2 lignes :
# Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
# & "<Chemin>\install-folder-handler(1).ps1"

#  Vérifier le chemin $allowed 


$dir    = Join-Path $env:LOCALAPPDATA 'SoundTouchFolder'
$script = Join-Path $dir 'open-folder.ps1'
New-Item -ItemType Directory -Force -Path $dir | Out-Null

# Script appelé par le navigateur : reçoit l'URL stfolder:<chemin UNC encodé>
@'
param([string]$Url)
$allowed = '\\192.168.1.116\pi\sc_tools\Music\mp3'
$p = [uri]::UnescapeDataString(($Url -replace '^stfolder:(//)?', '')).TrimEnd('/')a
# Sécurité : uniquement le partage de musique, sans remontée de dossier
if ($p.StartsWith($allowed, [StringComparison]::OrdinalIgnoreCase) -and -not (($p -split '\\') -contains '..')) {
    Start-Process explorer.exe -ArgumentList ('"{0}"' -f $p)
}
'@ | Set-Content -Path $script -Encoding UTF8

$key = 'HKCU:\Software\Classes\stfolder'
New-Item -Path "$key\shell\open\command" -Force | Out-Null
Set-ItemProperty -Path $key -Name '(default)' -Value 'URL:SoundTouch Folder'
New-ItemProperty -Path $key -Name 'URL Protocol' -Value '' -PropertyType String -Force | Out-Null
Set-ItemProperty -Path "$key\shell\open\command" -Name '(default)' -Value (
    'powershell.exe -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "{0}" "%1"' -f $script)

Write-Host 'Protocole stfolder: installé. Au premier clic, le navigateur demandera l''autorisation (cocher "toujours autoriser").'
