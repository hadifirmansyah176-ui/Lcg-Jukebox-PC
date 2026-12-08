; Installer Jukebox-PC (Inno Setup)
#define NamaApp "Jukebox-PC"
#define VersiApp "1.0"

[Setup]
AppId={{6B1F6C3E-4A2D-4E7B-9C55-1D2F0A7E8B31}
AppName={#NamaApp}
AppVersion={#VersiApp}
AppPublisher=Anonim
DefaultDirName={commonpf32}\Jukebox-PC
DefaultGroupName={#NamaApp}
DisableProgramGroupPage=yes
PrivilegesRequired=admin
OutputDir=Output
OutputBaseFilename=Jukebox-PC-Setup
SetupIconFile=icon.ico
UninstallDisplayIcon={app}\LCGJukebox.exe
WizardImageFile=wizard_besar.bmp
WizardSmallImageFile=wizard_kecil.bmp
WizardStyle=modern
Compression=lzma2
SolidCompression=yes
ShowTaskbarButton=yes

[Tasks]
Name: "desktopicon"; Description: "Buat shortcut di Desktop"; GroupDescription: "Shortcut:"; Flags: checkedonce

[Files]
Source: "dist\LCGJukebox.exe"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autodesktop}\Jukebox-PC"; Filename: "{app}\LCGJukebox.exe"; Tasks: desktopicon
Name: "{group}\Jukebox-PC"; Filename: "{app}\LCGJukebox.exe"
Name: "{group}\Uninstall Jukebox-PC"; Filename: "{uninstallexe}"

[Run]
Filename: "{app}\LCGJukebox.exe"; Description: "Jalankan Jukebox-PC sekarang"; Flags: nowait postinstall skipifsilent
