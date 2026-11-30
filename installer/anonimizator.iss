; Instalator Anonimizatora (Inno Setup 6). Budowanie: installer\build.ps1
; Parametry z build.ps1: AppVersion, StagingDir, ModelsDir, OutputDir, CompressionMode,
; WithPolish, WithEnglish, WithTesseract, Sign.
;
; Instalacja bez kreatora (np. Intune/GPO), przykład trybu stanowiskowego:
;   Anonimizator-setup.exe /VERYSILENT /SUPPRESSMSGBOXES /MODE=station
; Tryb serwerowy bez kreatora:
;   ... /MODE=server /PORT=8443 /CERT=C:\certy\serwer.crt /KEY=C:\certy\serwer.key
;       /LDAPURL=ldaps://dc01.urzad.local /DOMAIN=urzad.local /BASEDN=DC=urzad,DC=local
;       /LDAPCA=C:\certy\ca.crt
; Sprawdzanie aktualizacji (GitHub Releases) wyłączone przez administratora: /UPDATECHECK=0
; (włączenie z powrotem: /UPDATECHECK=1; bez parametru: bez zmian, nowa instalacja = włączone).
;
; Aktualizacja (instalator uruchomiony na istniejącej instalacji): anonimizator.env zostaje
; bez zmian (poza listą języków, ścieżką Tesseracta i ewentualnym /UPDATECHECK), strony trybu,
; sieci, AD i konta awaryjnego są pomijane. Dane w %LOCALAPPDATA%\Anonimizator (stanowisko)
; i %ProgramData%\Anonimizator (serwer) nie są nigdy usuwane. Pełna rekonfiguracja: /RECONFIGURE=1.

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif
#ifndef CompressionMode
  #define CompressionMode "lzma2/ultra64"
#endif
#ifndef OutputDir
  #define OutputDir "build\wynik"
#endif

[Setup]
AppId={{6E0D8C1B-2F4A-4C9B-9E7D-3A51B2C4D8F0}
AppName=Anonimizator
AppVersion={#AppVersion}
AppVerName=Anonimizator {#AppVersion}
AppPublisher=presidio-desktop (projekt open source, AGPL-3.0)
AppPublisherURL=https://github.com/wlado66/presidio-desktop
AppSupportURL=https://github.com/wlado66/presidio-desktop/issues
; Ekran licencji (GNU AGPL-3.0) do akceptacji w kreatorze. /SILENT i /VERYSILENT go pomijają
; (np. Intune/GPO); tekst licencji trafia też do {app}\LICENSE.txt.
LicenseFile={#StagingDir}\LICENSE.txt
DefaultDirName={autopf}\Anonimizator
DefaultGroupName=Anonimizator
DisableProgramGroupPage=yes
PrivilegesRequired=admin
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
Compression={#CompressionMode}
SolidCompression=yes
LZMAUseSeparateProcess=yes
DiskSpanning=no
OutputDir={#OutputDir}
OutputBaseFilename=Anonimizator-{#AppVersion}-instalator
WizardStyle=modern
ShowLanguageDialog=auto
UninstallDisplayName=Anonimizator
CloseApplications=yes
SetupLogging=yes
#ifdef Sign
SignTool=signtool
SignedUninstaller=yes
#endif

[Languages]
Name: "pl"; MessagesFile: "compiler:Languages\Polish.isl"
Name: "en"; MessagesFile: "compiler:Default.isl"

[Messages]
pl.LicenseLabel3=Program jest udostępniany na licencji GNU Affero General Public License v3.0. Oficjalny tekst licencji jest w języku angielskim. Przeczytaj go i zaakceptuj, aby kontynuować instalację.
en.LicenseLabel3=This program is licensed under the GNU Affero General Public License v3.0. Please read the license and accept it to continue the installation.

[CustomMessages]
pl.ModeTitle=Tryb pracy
pl.ModeDesc=Jak aplikacja ma działać na tym komputerze?
pl.ModeStation=Stanowisko – okno aplikacji na tym komputerze, bez logowania, w pełni offline
pl.ModeServer=Serwer – usługa Windows w sieci LAN (HTTPS, logowanie Active Directory, do ok. 10 użytkowników)
pl.NetTitle=Serwer: sieć i HTTPS
pl.NetDesc=Port i certyfikat serwera (pliki PEM). Certyfikat wystawia zwykle urzędowy CA.
pl.NetPort=Port HTTPS:
pl.NetCert=Plik certyfikatu serwera (.crt / .pem):
pl.NetKey=Plik klucza prywatnego (.key / .pem):
pl.AdTitle=Serwer: Active Directory
pl.AdDesc=Logowanie kontami domenowymi przez LDAPS. Uprawnienia nadają grupy AD.
pl.AdUrl=Adres kontrolera domeny (ldaps://…):
pl.AdDomain=Domena (sufiks UPN, np. urzad.local):
pl.AdBaseDn=Baza wyszukiwania (np. DC=urzad,DC=local):
pl.AdCa=Certyfikat CA domeny (.crt / .pem, puste = magazyn systemu):
pl.AdUsers=Grupa użytkowników:
pl.AdAdmins=Grupa administratorów:
pl.AdDeanon=Grupa z prawem deanonimizacji:
pl.AdminTitle=Serwer: awaryjne konto administratora
pl.AdminDesc=Na wypadek braku dostępu do AD. Zostaw hasło puste, żeby konto było wyłączone (zalecane).
pl.AdminLogin=Login:
pl.AdminPass=Hasło (co najmniej 12 znaków):
pl.AdminPass2=Powtórz hasło:
pl.ErrPort=Podaj port z zakresu 1–65535.
pl.ErrFile=Nie znaleziono pliku: %1
pl.ErrLdap=Adres kontrolera musi zaczynać się od ldaps:// albo ldap:// (wtedy wymagany StartTLS).
pl.ErrRequired=Uzupełnij wszystkie wymagane pola.
pl.ErrPassLen=Hasło musi mieć co najmniej 12 znaków.
pl.ErrPassMatch=Hasła się różnią.
pl.ErrHash=Nie udało się utworzyć skrótu hasła konta awaryjnego.
pl.ErrService=Nie udało się zainstalować lub uruchomić usługi (kod %1). Szczegóły w dzienniku instalacji.
pl.CompMain=Aplikacja (wymagana)
pl.CompPl=Model języka polskiego (spaCy pl_core_news_lg, wymagany)
pl.CompEn=Model języka angielskiego (spaCy en_core_web_lg)
pl.CompOcr=OCR Tesseract (polski i angielski) – skany PDF i obrazy
pl.RunApp=Uruchom Anonimizator
pl.Finished=Serwer działa pod adresem https://%1:%2/ . Konfiguracja: %3
pl.Upgrade=Aktualizacja istniejącej instalacji: konfiguracja i dane zostają bez zmian (%1).
en.ModeTitle=Mode
en.ModeDesc=How should the application run on this computer?
en.ModeStation=Workstation – application window on this computer, no sign-in, fully offline
en.ModeServer=Server – Windows service on the LAN (HTTPS, Active Directory sign-in, up to ~10 users)
en.NetTitle=Server: network and HTTPS
en.NetDesc=Port and server certificate (PEM files).
en.NetPort=HTTPS port:
en.NetCert=Server certificate file (.crt / .pem):
en.NetKey=Private key file (.key / .pem):
en.AdTitle=Server: Active Directory
en.AdDesc=Sign-in with domain accounts over LDAPS. Permissions come from AD groups.
en.AdUrl=Domain controller address (ldaps://…):
en.AdDomain=Domain (UPN suffix, e.g. company.local):
en.AdBaseDn=Search base (e.g. DC=company,DC=local):
en.AdCa=Domain CA certificate (.crt / .pem, empty = system store):
en.AdUsers=Users group:
en.AdAdmins=Administrators group:
en.AdDeanon=Deanonymization group:
en.AdminTitle=Server: emergency administrator account
en.AdminDesc=For when AD is unavailable. Leave the password empty to keep it disabled (recommended).
en.AdminLogin=Login:
en.AdminPass=Password (at least 12 characters):
en.AdminPass2=Repeat password:
en.ErrPort=Enter a port between 1 and 65535.
en.ErrFile=File not found: %1
en.ErrLdap=The address must start with ldaps:// or ldap:// (StartTLS is then required).
en.ErrRequired=Fill in all required fields.
en.ErrPassLen=The password must have at least 12 characters.
en.ErrPassMatch=Passwords do not match.
en.ErrHash=Could not create the emergency account password hash.
en.ErrService=Could not install or start the service (code %1). See the setup log.
en.CompMain=Application (required)
en.CompPl=Polish language model (spaCy pl_core_news_lg, required)
en.CompEn=English language model (spaCy en_core_web_lg)
en.CompOcr=Tesseract OCR (Polish and English) – scanned PDFs and images
en.RunApp=Start Anonimizator
en.Finished=The server runs at https://%1:%2/ . Configuration: %3
en.Upgrade=Upgrading the existing installation: configuration and data are kept (%1).

[Types]
Name: "full"; Description: "{code:FullTypeName}"
Name: "custom"; Description: "{code:CustomTypeName}"; Flags: iscustom

[Components]
Name: "main"; Description: "{cm:CompMain}"; Types: full custom; Flags: fixed
#ifdef WithPolish
Name: "pl"; Description: "{cm:CompPl}"; Types: full custom; Flags: fixed
#endif
#ifdef WithEnglish
Name: "en"; Description: "{cm:CompEn}"; Types: full
#endif
#ifdef WithTesseract
Name: "ocr"; Description: "{cm:CompOcr}"; Types: full
#endif

[Files]
Source: "{#StagingDir}\*"; DestDir: "{app}"; Excludes: "tesseract\*"; Components: main; Flags: ignoreversion recursesubdirs createallsubdirs
#ifdef WithPolish
Source: "{#ModelsDir}\pl_core_news_lg\*"; DestDir: "{app}\python\Lib\site-packages"; Components: pl; Flags: ignoreversion recursesubdirs createallsubdirs
#endif
#ifdef WithEnglish
Source: "{#ModelsDir}\en_core_web_lg\*"; DestDir: "{app}\python\Lib\site-packages"; Components: en; Flags: ignoreversion recursesubdirs createallsubdirs
#endif
#ifdef WithTesseract
Source: "{#StagingDir}\tesseract\*"; DestDir: "{app}\tesseract"; Components: ocr; Flags: ignoreversion recursesubdirs createallsubdirs
#endif

[Dirs]
Name: "{commonappdata}\Anonimizator"; Check: IsServer
Name: "{commonappdata}\Anonimizator\tls"; Check: IsServer
Name: "{commonappdata}\Anonimizator\logi"; Check: IsServer

[Icons]
Name: "{autoprograms}\Anonimizator"; Filename: "{app}\python\pythonw.exe"; Parameters: "-m desktop.launcher"; WorkingDir: "{app}"; Comment: "Anonimizacja danych osobowych"; Check: IsStation
Name: "{autodesktop}\Anonimizator"; Filename: "{app}\python\pythonw.exe"; Parameters: "-m desktop.launcher"; WorkingDir: "{app}"; Check: IsStation
Name: "{autoprograms}\Anonimizator – instrukcja"; Filename: "{sys}\notepad.exe"; Parameters: """{app}\docs\instrukcja-uzytkownika.md"""

[Run]
Filename: "{app}\python\pythonw.exe"; Parameters: "-m desktop.launcher"; WorkingDir: "{app}"; Description: "{cm:RunApp}"; Flags: postinstall nowait skipifsilent; Check: IsStation

[UninstallRun]
Filename: "{app}\service\AnonimizatorService.exe"; Parameters: "stop"; Flags: runhidden; RunOnceId: "StopService"
Filename: "{app}\service\AnonimizatorService.exe"; Parameters: "uninstall"; Flags: runhidden; RunOnceId: "RemoveService"
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall delete rule name=""Anonimizator"""; Flags: runhidden; RunOnceId: "RemoveFirewall"

[UninstallDelete]
Type: files; Name: "{app}\anonimizator.env"
Type: files; Name: "{app}\service\AnonimizatorService.xml"
Type: filesandordirs; Name: "{app}\service\*.log"

[Code]
var
  ModePage: TInputOptionWizardPage;
  NetPage, AdPage, AdminPage: TInputQueryWizardPage;
  ServerMode: Boolean;
  IsUpgrade: Boolean;
  PrevDir: String;

function FullTypeName(Param: String): String;
begin
  if ActiveLanguage = 'pl' then Result := 'Pełna instalacja' else Result := 'Full installation';
end;

function CustomTypeName(Param: String): String;
begin
  if ActiveLanguage = 'pl' then Result := 'Wybór składników' else Result := 'Custom';
end;

function IsServer: Boolean;
begin
  Result := ServerMode;
end;

function IsStation: Boolean;
begin
  Result := not ServerMode;
end;

function ServerConfigPath: String;
begin
  Result := ExpandConstant('{commonappdata}\Anonimizator\anonimizator.env');
end;

function ConfigPath: String;
begin
  if ServerMode then
    Result := ServerConfigPath
  else
    Result := ExpandConstant('{app}\anonimizator.env');
end;

{ Katalog poprzedniej instalacji (klucz deinstalatora Inno Setup dla tego AppId). }
function PreviousAppDir: String;
var
  Key: String;
begin
  Result := '';
  Key := 'Software\Microsoft\Windows\CurrentVersion\Uninstall\{6E0D8C1B-2F4A-4C9B-9E7D-3A51B2C4D8F0}_is1';
  if not RegQueryStringValue(HKLM64, Key, 'InstallLocation', Result) then
    RegQueryStringValue(HKLM32, Key, 'InstallLocation', Result);
  Result := RemoveBackslashUnlessRoot(Result);
end;

{ Wartość KLUCZ=... z pliku konfiguracji (bez cudzysłowów). }
function ConfigValue(Path, Key: String): String;
var
  Lines: TArrayOfString;
  I: Integer;
begin
  Result := '';
  if LoadStringsFromFile(Path, Lines) then
    for I := 0 to GetArrayLength(Lines) - 1 do
      if Pos(Key + '=', Trim(Lines[I])) = 1 then
      begin
        Result := Trim(Copy(Trim(Lines[I]), Length(Key) + 2, MaxInt));
        StringChangeEx(Result, '''', '', True);
        StringChangeEx(Result, '"', '', True);
      end;
end;

{ Istniejąca instalacja z konfiguracją: aktualizacja bez pytania o tryb, AD itd. }
procedure DetectUpgrade;
begin
  IsUpgrade := False;
  PrevDir := PreviousAppDir;
  if ExpandConstant('{param:RECONFIGURE|0}') = '1' then
    Exit;
  if (PrevDir <> '') and FileExists(ServerConfigPath) and
     FileExists(PrevDir + '\service\AnonimizatorService.xml') then
  begin
    IsUpgrade := True;
    ServerMode := True;
  end
  else if (PrevDir <> '') and FileExists(PrevDir + '\anonimizator.env') then
  begin
    IsUpgrade := True;
    ServerMode := False;
  end;
  Log(Format('Aktualizacja: %d, serwer: %d, poprzedni katalog: %s', [Ord(IsUpgrade), Ord(ServerMode), PrevDir]));
end;

{ /UPDATECHECK=0|1 -> wartość ANONIMIZATOR_UPDATE_CHECK, '' = bez zmian. }
function UpdateCheckParam: String;
var
  V: String;
begin
  V := Lowercase(Trim(ExpandConstant('{param:UPDATECHECK|}')));
  if (V = '0') or (V = 'false') or (V = 'nie') or (V = 'no') then
    Result := 'false'
  else if (V = '1') or (V = 'true') or (V = 'tak') or (V = 'yes') then
    Result := 'true'
  else
    Result := '';
end;

procedure InitializeWizard;
var
  Mode: String;
begin
  ModePage := CreateInputOptionPage(wpSelectDir, CustomMessage('ModeTitle'),
    CustomMessage('ModeDesc'), '', True, False);
  ModePage.Add(CustomMessage('ModeStation'));
  ModePage.Add(CustomMessage('ModeServer'));
  Mode := Lowercase(ExpandConstant('{param:MODE|station}'));
  DetectUpgrade;
  if IsUpgrade then
    ModePage.SelectedValueIndex := Ord(ServerMode)
  else
    ModePage.SelectedValueIndex := Ord(Mode = 'server');

  NetPage := CreateInputQueryPage(ModePage.ID, CustomMessage('NetTitle'), CustomMessage('NetDesc'), '');
  NetPage.Add(CustomMessage('NetPort'), False);
  NetPage.Add(CustomMessage('NetCert'), False);
  NetPage.Add(CustomMessage('NetKey'), False);
  NetPage.Values[0] := ExpandConstant('{param:PORT|8443}');
  if IsUpgrade and ServerMode and (ConfigValue(ServerConfigPath, 'ANONIMIZATOR_PORT') <> '') then
    NetPage.Values[0] := ConfigValue(ServerConfigPath, 'ANONIMIZATOR_PORT');
  NetPage.Values[1] := ExpandConstant('{param:CERT|}');
  NetPage.Values[2] := ExpandConstant('{param:KEY|}');

  AdPage := CreateInputQueryPage(NetPage.ID, CustomMessage('AdTitle'), CustomMessage('AdDesc'), '');
  AdPage.Add(CustomMessage('AdUrl'), False);
  AdPage.Add(CustomMessage('AdDomain'), False);
  AdPage.Add(CustomMessage('AdBaseDn'), False);
  AdPage.Add(CustomMessage('AdCa'), False);
  AdPage.Add(CustomMessage('AdUsers'), False);
  AdPage.Add(CustomMessage('AdAdmins'), False);
  AdPage.Add(CustomMessage('AdDeanon'), False);
  AdPage.Values[0] := ExpandConstant('{param:LDAPURL|ldaps://}');
  AdPage.Values[1] := ExpandConstant('{param:DOMAIN|}');
  AdPage.Values[2] := ExpandConstant('{param:BASEDN|}');
  AdPage.Values[3] := ExpandConstant('{param:LDAPCA|}');
  AdPage.Values[4] := ExpandConstant('{param:GROUPUSERS|Presidio-Users}');
  AdPage.Values[5] := ExpandConstant('{param:GROUPADMINS|Presidio-Admins}');
  AdPage.Values[6] := ExpandConstant('{param:GROUPDEANON|Presidio-Deanonymize}');

  AdminPage := CreateInputQueryPage(AdPage.ID, CustomMessage('AdminTitle'), CustomMessage('AdminDesc'), '');
  AdminPage.Add(CustomMessage('AdminLogin'), False);
  AdminPage.Add(CustomMessage('AdminPass'), True);
  AdminPage.Add(CustomMessage('AdminPass2'), True);
  AdminPage.Values[0] := 'admin-awaryjny';
end;

function ShouldSkipPage(PageID: Integer): Boolean;
begin
  ServerMode := ModePage.SelectedValueIndex = 1;
  if IsUpgrade then
    Result := (PageID = ModePage.ID) or (PageID = NetPage.ID) or (PageID = AdPage.ID) or
      (PageID = AdminPage.ID)
  else
    Result := (not ServerMode) and
      ((PageID = NetPage.ID) or (PageID = AdPage.ID) or (PageID = AdminPage.ID));
end;

function RequireFile(Path: String): Boolean;
begin
  Result := FileExists(Path);
  if not Result then
    MsgBox(FmtMessage(CustomMessage('ErrFile'), [Path]), mbError, MB_OK);
end;

function NextButtonClick(CurPageID: Integer): Boolean;
var
  Port: Integer;
  Url: String;
begin
  Result := True;
  ServerMode := ModePage.SelectedValueIndex = 1;
  if CurPageID = NetPage.ID then
  begin
    Port := StrToIntDef(Trim(NetPage.Values[0]), 0);
    if (Port < 1) or (Port > 65535) then
    begin
      MsgBox(CustomMessage('ErrPort'), mbError, MB_OK);
      Result := False;
    end
    else
      Result := RequireFile(Trim(NetPage.Values[1])) and RequireFile(Trim(NetPage.Values[2]));
  end
  else if CurPageID = AdPage.ID then
  begin
    Url := Lowercase(Trim(AdPage.Values[0]));
    if (Trim(AdPage.Values[1]) = '') or (Trim(AdPage.Values[2]) = '') or (Trim(AdPage.Values[4]) = '') then
    begin
      MsgBox(CustomMessage('ErrRequired'), mbError, MB_OK);
      Result := False;
    end
    else if not ((Pos('ldaps://', Url) = 1) or (Pos('ldap://', Url) = 1)) or (Length(Url) < 10) then
    begin
      MsgBox(CustomMessage('ErrLdap'), mbError, MB_OK);
      Result := False;
    end
    else if Trim(AdPage.Values[3]) <> '' then
      Result := RequireFile(Trim(AdPage.Values[3]));
  end
  else if CurPageID = AdminPage.ID then
  begin
    if AdminPage.Values[1] <> '' then
    begin
      if Length(AdminPage.Values[1]) < 12 then
      begin
        MsgBox(CustomMessage('ErrPassLen'), mbError, MB_OK);
        Result := False;
      end
      else if AdminPage.Values[1] <> AdminPage.Values[2] then
      begin
        MsgBox(CustomMessage('ErrPassMatch'), mbError, MB_OK);
        Result := False;
      end;
    end;
  end;
end;

{ Wartość w pliku .env w pojedynczych cudzysłowach (bez interpolacji, np. „$” w skrócie argon2). }
function Quote(Value: String): String;
begin
  StringChangeEx(Value, '''', '', True);
  Result := '''' + Value + '''';
end;

function Languages: String;
begin
  Result := '["pl"';
  if WizardIsComponentSelected('en') then Result := Result + ',"en"';
  Result := Result + ']';
end;

function HashAdminPassword(var Hash: String): Boolean;
var
  InFile, OutFile: String;
  Code: Integer;
  Raw: AnsiString;
  Pwd: TArrayOfString;
begin
  Result := False;
  InFile := ExpandConstant('{tmp}\haslo.txt');
  OutFile := ExpandConstant('{tmp}\skrot.txt');
  { Hasło trafia do pliku w prywatnym katalogu tymczasowym instalatora i jest od razu usuwane. }
  SetArrayLength(Pwd, 1);
  Pwd[0] := AdminPage.Values[1];
  if SaveStringsToUTF8File(InFile, Pwd, False) then
  begin
    if Exec(ExpandConstant('{app}\python\python.exe'), '-m app.auth.hash_cli "' + InFile + '" "' + OutFile + '"',
      ExpandConstant('{app}'), SW_HIDE, ewWaitUntilTerminated, Code) and (Code = 0) then
      Result := LoadStringFromFile(OutFile, Raw);
    Hash := Trim(String(Raw));
  end;
  DeleteFile(InFile);
  DeleteFile(OutFile);
end;

procedure CopyIntoData(Source, Name: String; var Target: String);
begin
  Target := ExpandConstant('{commonappdata}\Anonimizator\tls\') + Name;
  FileCopy(Source, Target, False);
end;

var
  ConfigLines: TArrayOfString;

{ Pascal Script nie ma procedur zagnieżdżonych, stąd tablica globalna. }
procedure AddConfigLine(Line: String);
var
  N: Integer;
begin
  N := GetArrayLength(ConfigLines);
  SetArrayLength(ConfigLines, N + 1);
  ConfigLines[N] := Line;
end;

procedure WriteConfig;
var
  Cert, Key, Ca, Hash: String;
begin
  SetArrayLength(ConfigLines, 0);
  AddConfigLine('# Konfiguracja Anonimizatora (utworzona przez instalator). Opis zmiennych: README.md');
  AddConfigLine('ANONIMIZATOR_LANGUAGES=' + Languages);
  if WizardIsComponentSelected('ocr') then
    AddConfigLine('ANONIMIZATOR_TESSERACT_CMD=' + Quote(ExpandConstant('{app}\tesseract\tesseract.exe')));
  if not ServerMode then
    AddConfigLine('ANONIMIZATOR_MODE=station')
  else
  begin
    CopyIntoData(Trim(NetPage.Values[1]), 'serwer.crt', Cert);
    CopyIntoData(Trim(NetPage.Values[2]), 'serwer.key', Key);
    AddConfigLine('ANONIMIZATOR_MODE=server');
    AddConfigLine('ANONIMIZATOR_HOST=0.0.0.0');
    AddConfigLine('ANONIMIZATOR_PORT=' + Trim(NetPage.Values[0]));
    AddConfigLine('ANONIMIZATOR_DATA_DIR=' + Quote(ExpandConstant('{commonappdata}\Anonimizator')));
    AddConfigLine('ANONIMIZATOR_SSL_CERTFILE=' + Quote(Cert));
    AddConfigLine('ANONIMIZATOR_SSL_KEYFILE=' + Quote(Key));
    AddConfigLine('ANONIMIZATOR_LDAP_URL=' + Quote(Trim(AdPage.Values[0])));
    AddConfigLine('ANONIMIZATOR_LDAP_DOMAIN=' + Quote(Trim(AdPage.Values[1])));
    AddConfigLine('ANONIMIZATOR_LDAP_BASE_DN=' + Quote(Trim(AdPage.Values[2])));
    if Trim(AdPage.Values[3]) <> '' then
    begin
      CopyIntoData(Trim(AdPage.Values[3]), 'ca-domeny.crt', Ca);
      AddConfigLine('ANONIMIZATOR_LDAP_CA_FILE=' + Quote(Ca));
    end;
    AddConfigLine('ANONIMIZATOR_GROUP_USERS=' + Quote(Trim(AdPage.Values[4])));
    AddConfigLine('ANONIMIZATOR_GROUP_ADMINS=' + Quote(Trim(AdPage.Values[5])));
    AddConfigLine('ANONIMIZATOR_GROUP_DEANONYMIZE=' + Quote(Trim(AdPage.Values[6])));
    if AdminPage.Values[1] <> '' then
    begin
      if HashAdminPassword(Hash) and (Hash <> '') then
      begin
        AddConfigLine('ANONIMIZATOR_LOCAL_ADMIN_USER=' + Quote(Lowercase(Trim(AdminPage.Values[0]))));
        AddConfigLine('ANONIMIZATOR_LOCAL_ADMIN_HASH=' + Quote(Hash));
      end
      else
        MsgBox(CustomMessage('ErrHash'), mbError, MB_OK);
    end;
  end;
  if UpdateCheckParam <> '' then
    AddConfigLine('ANONIMIZATOR_UPDATE_CHECK=' + UpdateCheckParam);
  SaveStringsToUTF8File(ConfigPath, ConfigLines, False);
end;

{ Zamienia albo dopisuje KLUCZ=wartość w ConfigLines (pozostałe wiersze bez zmian). }
procedure SetConfigLine(Key, Value: String);
var
  I: Integer;
  Found: Boolean;
begin
  Found := False;
  for I := 0 to GetArrayLength(ConfigLines) - 1 do
    if Pos(Key + '=', Trim(ConfigLines[I])) = 1 then
    begin
      ConfigLines[I] := Key + '=' + Value;
      Found := True;
    end;
  if not Found then
    AddConfigLine(Key + '=' + Value);
end;

{ Aktualizacja: istniejąca konfiguracja zostaje; zmieniamy tylko wiersze zależne od
  wybranych składników i (jeśli podano) /UPDATECHECK. }
procedure UpdateConfig;
begin
  SetArrayLength(ConfigLines, 0);
  if not LoadStringsFromFile(ConfigPath, ConfigLines) then
  begin
    WriteConfig;
    Exit;
  end;
  SetConfigLine('ANONIMIZATOR_LANGUAGES', Languages);
  if WizardIsComponentSelected('ocr') then
    SetConfigLine('ANONIMIZATOR_TESSERACT_CMD', Quote(ExpandConstant('{app}\tesseract\tesseract.exe')));
  if UpdateCheckParam <> '' then
    SetConfigLine('ANONIMIZATOR_UPDATE_CHECK', UpdateCheckParam);
  SaveStringsToUTF8File(ConfigPath, ConfigLines, False);
end;

procedure RunHidden(FileName, Params: String);
var
  Code: Integer;
begin
  Exec(FileName, Params, '', SW_HIDE, ewWaitUntilTerminated, Code);
  Log(Format('%s %s -> %d', [FileName, Params, Code]));
end;

procedure InstallService;
var
  Xml: AnsiString;
  S, Data: String;
  Code: Integer;
begin
  Data := ExpandConstant('{commonappdata}\Anonimizator');
  { Katalog danych: tylko Administratorzy, SYSTEM i konto usługi (LocalService). }
  RunHidden(ExpandConstant('{sys}\icacls.exe'),
    '"' + Data + '" /inheritance:r /grant:r *S-1-5-32-544:(OI)(CI)F *S-1-5-18:(OI)(CI)F *S-1-5-19:(OI)(CI)M /T /Q');
  LoadStringFromFile(ExpandConstant('{app}\service\AnonimizatorService.xml.template'), Xml);
  S := String(Xml);
  StringChangeEx(S, '@APP@', ExpandConstant('{app}'), True);
  StringChangeEx(S, '@DATA@', Data, True);
  StringChangeEx(S, '@CONFIG@', ConfigPath, True);
  SaveStringToFile(ExpandConstant('{app}\service\AnonimizatorService.xml'), S, False);
  { Aktualizacja: najpierw zatrzymaj i usuń starą usługę (błędy pomijamy). }
  RunHidden(ExpandConstant('{app}\service\AnonimizatorService.exe'), 'stop');
  RunHidden(ExpandConstant('{app}\service\AnonimizatorService.exe'), 'uninstall');
  RunHidden(ExpandConstant('{sys}\netsh.exe'), 'advfirewall firewall delete rule name="Anonimizator"');
  RunHidden(ExpandConstant('{sys}\netsh.exe'),
    'advfirewall firewall add rule name="Anonimizator" dir=in action=allow protocol=TCP profile=domain,private localport=' + Trim(NetPage.Values[0]));
  if not Exec(ExpandConstant('{app}\service\AnonimizatorService.exe'), 'install', '', SW_HIDE, ewWaitUntilTerminated, Code) or (Code <> 0) then
    MsgBox(FmtMessage(CustomMessage('ErrService'), [IntToStr(Code)]), mbError, MB_OK)
  else if not Exec(ExpandConstant('{app}\service\AnonimizatorService.exe'), 'start', '', SW_HIDE, ewWaitUntilTerminated, Code) or (Code <> 0) then
    MsgBox(FmtMessage(CustomMessage('ErrService'), [IntToStr(Code)]), mbError, MB_OK);
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  { Aktualizacja serwera: zatrzymaj usługę, zanim pliki aplikacji zostaną podmienione. }
  if (CurStep = ssInstall) and IsUpgrade and ServerMode then
    RunHidden(PrevDir + '\service\AnonimizatorService.exe', 'stop');
  if CurStep = ssPostInstall then
  begin
    if IsUpgrade then
      UpdateConfig
    else
      WriteConfig;
    if ServerMode then
      InstallService;
  end;
end;

function UpdateReadyMemo(Space, NewLine, MemoUserInfoInfo, MemoDirInfo, MemoTypeInfo,
  MemoComponentsInfo, MemoGroupInfo, MemoTasksInfo: String): String;
begin
  Result := MemoDirInfo + NewLine + NewLine + MemoComponentsInfo + NewLine + NewLine;
  if IsUpgrade then
    Result := Result + FmtMessage(CustomMessage('Upgrade'), [ConfigPath]) + NewLine + NewLine;
  if ServerMode then
    Result := Result + CustomMessage('ModeServer') + NewLine + Space + 'https://' +
      GetComputerNameString + ':' + Trim(NetPage.Values[0]) + '/' + NewLine + Space +
      'LDAP: ' + Trim(AdPage.Values[0])
  else
    Result := Result + CustomMessage('ModeStation');
end;
