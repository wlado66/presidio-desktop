<#
.SYNOPSIS
  Buduje instalator Anonimizatora (Inno Setup) z przenośnym Pythonem, modelami i Tesseractem.

.DESCRIPTION
  Pobieranie odbywa się wyłącznie podczas budowania (na komputerze budującym / w CI).
  Zainstalowana aplikacja działa w pełni offline: wszystko, czego potrzebuje, jest w paczce.

  Wymagane: Windows, uv, Node.js 22, Inno Setup 6 (ISCC.exe), 7-Zip. Opcjonalnie: signtool (podpis).

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File installer\build.ps1
  powershell -File installer\build.ps1 -Models pl_core_news_lg -Compression lzma2/fast
#>
[CmdletBinding()]
param(
    [string]$PythonVersion = "3.12.10",
    [string[]]$Models = @("pl_core_news_lg", "en_core_web_lg"),
    [string]$WinSWVersion = "2.12.0",
    # Pusty: najnowsze wydanie UB Mannheim (API GitHub, opcjonalnie z GITHUB_TOKEN). W CI stały adres z TESSERACT_URL.
    [string]$TesseractUrl = $env:TESSERACT_URL,
    # Oczekiwana suma SHA-256 instalatora Tesseracta; przy niezgodności build jest przerywany. Pusty: bez sprawdzania.
    [string]$TesseractSha256 = $env:TESSERACT_SHA256,
    [string]$Compression = "lzma2/ultra64",
    [switch]$SkipTesseract,
    [switch]$SkipFrontend,
    # Podpis: odcisk SHA-1 certyfikatu do podpisywania kodu w magazynie (lub $env:SIGN_CERT_THUMBPRINT).
    [string]$SignThumbprint = $env:SIGN_CERT_THUMBPRINT,
    [string]$TimestampUrl = "http://timestamp.digicert.com"
)

$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"
$Root = Split-Path -Parent $PSScriptRoot
$Build = Join-Path $PSScriptRoot "build"
$Staging = Join-Path $Build "staging"
$ModelsDir = Join-Path $Build "models"
$Downloads = Join-Path $Build "pobrane"

function Step($text) { Write-Host "`n==> $text" -ForegroundColor Cyan }

function Get-File($url, $target) {
    if (-not (Test-Path $target)) {
        Write-Host "    pobieranie $url"
        Invoke-WebRequest -Uri $url -OutFile "$target.part" -UseBasicParsing
        Move-Item "$target.part" $target
    }
}

function Invoke-Checked {
    param([scriptblock]$Block)
    & $Block
    if ($LASTEXITCODE -ne 0) { throw "Polecenie zakończone kodem $LASTEXITCODE" }
}

# --- wersje -------------------------------------------------------------------------
$AppVersion = (Select-String -Path (Join-Path $Root "pyproject.toml") -Pattern '^version = "(.+)"').Matches[0].Groups[1].Value
$SpacyVersion = (Select-String -Path (Join-Path $Root "uv.lock") -Pattern '^name = "spacy"' -Context 0, 1).Context.PostContext[0] -replace '^version = "(.+)"$', '$1'
$SpacyMinor = ($SpacyVersion -split '\.')[0..1] -join '.'
Write-Host "Anonimizator $AppVersion, Python $PythonVersion, spaCy $SpacyVersion (modele $SpacyMinor.x)"

Step "Czyszczenie katalogu budowania"
if (Test-Path $Staging) { Remove-Item -Recurse -Force $Staging }
if (Test-Path $ModelsDir) { Remove-Item -Recurse -Force $ModelsDir }
New-Item -ItemType Directory -Force -Path $Staging, $ModelsDir, $Downloads | Out-Null

# --- Python (embeddable) -----------------------------------------------------------
Step "Przenośny Python $PythonVersion"
$pyZip = Join-Path $Downloads "python-$PythonVersion-embed-amd64.zip"
Get-File "https://www.python.org/ftp/python/$PythonVersion/python-$PythonVersion-embed-amd64.zip" $pyZip
$PyDir = Join-Path $Staging "python"
Expand-Archive -Path $pyZip -DestinationPath $PyDir
$pth = Get-ChildItem $PyDir -Filter "python3*._pth" | Select-Object -First 1
$zipName = (Get-ChildItem $PyDir -Filter "python3*.zip" | Select-Object -First 1).Name
# Ścieżki modułów: biblioteka standardowa, pakiety, kod aplikacji (backend\app, desktop).
@($zipName, ".", "Lib\site-packages", "..\backend", "..", "import site") | Set-Content -Encoding ascii $pth.FullName

# --- zależności Pythona --------------------------------------------------------------
Step "Zależności Pythona (koła dla Windows x64)"
$req = Join-Path $Build "requirements.txt"
Push-Location $Root
Invoke-Checked { uv export --frozen --no-dev --extra desktop --no-hashes --no-emit-project --output-file $req }
Pop-Location
$Site = Join-Path $PyDir "Lib\site-packages"
# Pakiety bez kół (tylko czysty Python, np. proxy-tools dla pywebview) budowane ze źródeł osobno,
# reszta wyłącznie z gotowych kół dla Windows x64.
$SourceOk = @("proxy-tools")
$lines = Get-Content $req | Where-Object { $_ -match '^[A-Za-z0-9]' }
$fromSource = $lines | Where-Object { $SourceOk -contains ($_ -split '==')[0].Trim() }
$binary = $lines | Where-Object { $fromSource -notcontains $_ }
$reqBin = Join-Path $Build "requirements-kola.txt"
$reqSrc = Join-Path $Build "requirements-zrodla.txt"
$binary | Set-Content -Encoding ascii $reqBin
$fromSource | Set-Content -Encoding ascii $reqSrc
$pipArgs = @("--target", $Site, "--python-platform", "x86_64-pc-windows-msvc", "--python-version", "3.12", "--no-deps")
Invoke-Checked { uv pip install @pipArgs --only-binary :all: -r $reqBin }
if ($fromSource) { Invoke-Checked { uv pip install @pipArgs -r $reqSrc } }

Step "Modele spaCy: $($Models -join ', ')"
foreach ($model in $Models) {
    $whl = Join-Path $Downloads "$model-$SpacyMinor.0-py3-none-any.whl"
    Get-File "https://github.com/explosion/spacy-models/releases/download/$model-$SpacyMinor.0/$model-$SpacyMinor.0-py3-none-any.whl" $whl
    # Każdy model osobno: w instalatorze to osobny komponent (do wyboru).
    Invoke-Checked { uv pip install --target (Join-Path $ModelsDir $model) --no-deps $whl }
}

# --- kod aplikacji ----------------------------------------------------------------------
Step "Kod aplikacji"
Copy-Item -Recurse (Join-Path $Root "backend\app") (Join-Path $Staging "backend\app")
Copy-Item -Recurse (Join-Path $Root "desktop") (Join-Path $Staging "desktop")
Get-ChildItem $Staging -Recurse -Directory -Filter "__pycache__" | Remove-Item -Recurse -Force
Copy-Item (Join-Path $Root "README.md") $Staging
New-Item -ItemType Directory -Force -Path (Join-Path $Staging "docs") | Out-Null
Copy-Item (Join-Path $Root "docs\*.md") (Join-Path $Staging "docs")
Copy-Item (Join-Path $Root "THIRD_PARTY.md") $Staging
Copy-Item (Join-Path $Root "LICENSE") (Join-Path $Staging "LICENSE.txt")

if (-not $SkipFrontend) {
    Step "Frontend (npm ci + build)"
    Push-Location (Join-Path $Root "frontend")
    Invoke-Checked { npm ci --no-audit --no-fund }
    Invoke-Checked { npm run build }
    Pop-Location
}
$dist = Join-Path $Root "frontend\dist"
if (-not (Test-Path (Join-Path $dist "index.html"))) { throw "Brak zbudowanego frontendu: $dist" }
Copy-Item -Recurse $dist (Join-Path $Staging "frontend\dist")

# --- WinSW (usługa Windows, MIT) ------------------------------------------------------------
Step "WinSW $WinSWVersion"
$serviceDir = Join-Path $Staging "service"
New-Item -ItemType Directory -Force -Path $serviceDir | Out-Null
$winsw = Join-Path $Downloads "WinSW-x64-$WinSWVersion.exe"
Get-File "https://github.com/winsw/winsw/releases/download/v$WinSWVersion/WinSW-x64.exe" $winsw
Copy-Item $winsw (Join-Path $serviceDir "AnonimizatorService.exe")
Copy-Item (Join-Path $PSScriptRoot "winsw\Anonimizator.xml") (Join-Path $serviceDir "AnonimizatorService.xml.template")

# --- Tesseract (UB Mannheim, Apache 2.0) + język polski ----------------------------------------
if (-not $SkipTesseract) {
    Step "Tesseract OCR (pol + eng)"
    if (-not $TesseractUrl) {
        $headers = @{ "User-Agent" = "anonimizator-build" }
        if ($env:GITHUB_TOKEN) { $headers["Authorization"] = "Bearer $env:GITHUB_TOKEN" }
        $release = Invoke-RestMethod -Uri "https://api.github.com/repos/UB-Mannheim/tesseract/releases/latest" -Headers $headers
        $asset = $release.assets | Where-Object { $_.name -like "tesseract-ocr-w64-setup-*.exe" } | Select-Object -First 1
        if (-not $asset) { throw "Nie znaleziono instalatora Tesseracta w wydaniu $($release.tag_name)" }
        $TesseractUrl = $asset.browser_download_url
    }
    Write-Host "    Tesseract: $TesseractUrl"
    $tessSetup = Join-Path $Downloads (Split-Path -Leaf $TesseractUrl)
    Get-File $TesseractUrl $tessSetup
    if ($TesseractSha256) {
        $actual = (Get-FileHash $tessSetup -Algorithm SHA256).Hash
        if ($actual -ne $TesseractSha256.Trim()) {
            # Usuń plik, żeby kolejne uruchomienie nie użyło go z pamięci podręcznej.
            Remove-Item -Force $tessSetup
            throw "Niezgodna suma SHA-256 instalatora Tesseracta: oczekiwano $TesseractSha256, jest $actual"
        }
        Write-Host "    SHA-256 zgodna: $actual"
    }
    $tessDir = Join-Path $Build "tesseract"
    if (Test-Path $tessDir) { Remove-Item -Recurse -Force $tessDir }
    # Instalator NSIS rozpakowujemy 7-Zipem (bez instalowania w systemie, bez rejestru).
    $7z = (Get-Command 7z.exe -ErrorAction SilentlyContinue).Source
    if (-not $7z) { $7z = @("$env:ProgramFiles\7-Zip\7z.exe", "${env:ProgramFiles(x86)}\7-Zip\7z.exe") | Where-Object { Test-Path $_ } | Select-Object -First 1 }
    if (-not $7z) { throw "Do rozpakowania Tesseracta potrzebny jest 7-Zip (7z.exe)" }
    Invoke-Checked { & $7z x -y "-o$tessDir" $tessSetup | Out-Null }
    Get-ChildItem $tessDir -Directory -Filter '$*' | Remove-Item -Recurse -Force  # pliki techniczne NSIS
    if (-not (Test-Path (Join-Path $tessDir "tesseract.exe"))) {
        Get-ChildItem $tessDir | Format-Table -AutoSize | Out-String | Write-Host
        throw "Nie znaleziono tesseract.exe po rozpakowaniu instalatora"
    }
    $pol = Join-Path $tessDir "tessdata\pol.traineddata"
    Get-File "https://github.com/tesseract-ocr/tessdata/raw/main/pol.traineddata" $pol
    Copy-Item -Recurse $tessDir (Join-Path $Staging "tesseract")
    # Odinstalowanie kopii z katalogu budowania nie jest potrzebne: to tylko pliki.
    $uninst = Join-Path $Staging "tesseract\tesseract-uninstall.exe"
    if (Test-Path $uninst) { Remove-Item $uninst }
}

# --- kontrola paczki --------------------------------------------------------------------------
Step "Kontrola: import modułów w przenośnym Pythonie"
# Plik ._pth wyłącza PYTHONPATH, więc katalogi modeli dopisujemy do sys.path w poleceniu.
$modelPaths = ($Models | ForEach-Object { "r'" + (Join-Path $ModelsDir $_) + "'" }) -join ", "
$modelImports = ($Models + @("app.main", "app.server", "desktop.launcher", "fitz", "pdfplumber", "pytesseract",
    "presidio_analyzer", "presidio_anonymizer", "presidio_structured", "ldap3", "argon2", "webview")) -join ", "
$check = "import sys; sys.path[:0] = [$modelPaths]; import $modelImports; print('OK')"
Invoke-Checked { & (Join-Path $PyDir "python.exe") -c $check }

# --- Inno Setup ----------------------------------------------------------------------------------
Step "Kompilacja instalatora (Inno Setup)"
$iscc = (Get-Command ISCC.exe -ErrorAction SilentlyContinue).Source
if (-not $iscc) {
    $iscc = @("${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe", "$env:ProgramFiles\Inno Setup 6\ISCC.exe", "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe") |
        Where-Object { Test-Path $_ } | Select-Object -First 1
}
if (-not $iscc) { throw "Nie znaleziono ISCC.exe (Inno Setup 6)" }

$isccArgs = @(
    "/DAppVersion=$AppVersion",
    "/DStagingDir=$Staging",
    "/DModelsDir=$ModelsDir",
    "/DCompressionMode=$Compression",
    "/DOutputDir=$(Join-Path $Build 'wynik')"
)
if ($Models -contains "pl_core_news_lg") { $isccArgs += "/DWithPolish" }
if ($Models -contains "en_core_web_lg") { $isccArgs += "/DWithEnglish" }
if (-not $SkipTesseract) { $isccArgs += "/DWithTesseract" }
if ($SignThumbprint) {
    $signtool = (Get-Command signtool.exe -ErrorAction SilentlyContinue).Source
    if (-not $signtool) { throw "Podano certyfikat, ale nie znaleziono signtool.exe (Windows SDK)" }
    $isccArgs += "/DSign"
    $isccArgs += "/Ssigntool=`"$signtool`" sign /sha1 $SignThumbprint /fd sha256 /tr $TimestampUrl /td sha256 `$f"
}
Invoke-Checked { & $iscc @isccArgs (Join-Path $PSScriptRoot "anonimizator.iss") }

$setup = Get-ChildItem (Join-Path $Build "wynik") -Filter "*.exe" | Select-Object -First 1
$hash = (Get-FileHash $setup.FullName -Algorithm SHA256).Hash
"$hash  $($setup.Name)" | Set-Content -Encoding ascii "$($setup.FullName).sha256"
Write-Host "`nGotowe: $($setup.FullName)" -ForegroundColor Green
Write-Host "SHA-256: $hash"
