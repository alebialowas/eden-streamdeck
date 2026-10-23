$ErrorActionPreference = 'Stop'
function Invoke-Checked([scriptblock]$Command) { & $Command; if ($LASTEXITCODE -ne 0) { throw "Command failed: $Command" } }
$Root = Split-Path $PSScriptRoot -Parent
Set-Location $Root
New-Item -ItemType Directory -Force dist/windows | Out-Null
Invoke-Checked { python -m unittest discover -s Windows/tests -v }
Invoke-Checked { python Windows/prepare_payload.py .local/macos-release/EdenDeck-Instalador-1.1.0.zip .local/windows-payload }
Invoke-Checked { dotnet publish Windows/EdenDeck/EdenDeck.csproj -c Release -r win-x64 --self-contained true -p:PublishSingleFile=true -p:IncludeNativeLibrariesForSelfExtract=true -o dist/windows/app }
# Tesseract loads native libraries dynamically; keep them outside the .NET bundle.
$Nuget = ((& dotnet nuget locals global-packages --list) -replace '^global-packages:\s*','').Trim()
New-Item -ItemType Directory -Force dist/windows/app/x64 | Out-Null
Copy-Item "$Nuget/tesseract/5.2.0/x64/*.dll" dist/windows/app/x64
# Bundle the official Portuguese LSTM model and verify its immutable-source hash.
New-Item -ItemType Directory -Force dist/windows/app/tessdata | Out-Null
Invoke-WebRequest 'https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/87416418657359cb625c412a48b6e1d6d41c29bd/por.traineddata' -OutFile dist/windows/app/tessdata/por.traineddata
if ((Get-FileHash dist/windows/app/tessdata/por.traineddata -Algorithm SHA256).Hash.ToLowerInvariant() -ne 'c4932b937207a9514b7514d518b931a99938c02a28a5a5a553f8599ed58b7deb') { throw 'OCR model checksum mismatch' }
# App-local redistribution of Microsoft's installed VC runtime; no admin install.
$CRT = Get-ChildItem 'C:/Program Files/Microsoft Visual Studio/2022/*/VC/Redist/MSVC/*/x64/Microsoft.VC143.CRT' -Directory | Sort-Object FullName -Descending | Select-Object -First 1
if (!$CRT) { throw 'Visual Studio VC143 redistributable runtime is required' }
Copy-Item "$($CRT.FullName)/*.dll" dist/windows/app
# Preserve third-party notices alongside redistributable binaries.
Copy-Item Windows/licenses dist/windows/app/licenses -Recurse
Copy-Item Windows/THIRD-PARTY.md dist/windows/app
Copy-Item .local/windows-payload dist/windows/app/payload -Recurse
Copy-Item dist/windows/app/EdenDeck.exe dist/windows/app/payload/com.alebialowas.edendeck.sdPlugin/EdenBridge.exe
Copy-Item Windows/README.md dist/windows/app/LEIA-ME.md
$env:EDEN_WINDOWS_BRIDGE_BINARY = (Resolve-Path dist/windows/app/payload/com.alebialowas.edendeck.sdPlugin/EdenBridge.exe).Path
Invoke-Checked { python -m unittest discover -s Windows/tests -p test_bridge_windows.py -v }
Remove-Item Env:EDEN_WINDOWS_BRIDGE_BINARY
$process = Start-Process -FilePath dist/windows/app/EdenDeck.exe -ArgumentList '--self-test' -PassThru
if (!$process.WaitForExit(120000)) { $process.Kill(); throw 'Windows self-test timed out' }
if (Test-Path dist/windows/app/self-test-result.txt) { Get-Content dist/windows/app/self-test-result.txt }
if ($process.ExitCode -ne 0) { throw 'Windows self-test failed' }
$Compiler = "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe"
if (!(Test-Path $Compiler)) { throw 'Inno Setup 6 is required' }
Invoke-Checked { & $Compiler Windows/installer/EdenDeck.iss }
$Setup = Resolve-Path dist/windows/EdenDeck-Windows-Setup-1.2.0-preview.exe
$Installed = Join-Path $env:LOCALAPPDATA 'Programs/EdenDeck'
if (Test-Path $Installed) { throw 'Refuse to run installation smoke test over an existing install' }
$process = Start-Process $Setup -ArgumentList '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART' -Wait -PassThru
if ($process.ExitCode -ne 0 -or !(Test-Path "$Installed/EdenDeck.exe")) { throw 'Installer smoke test failed' }
$process = Start-Process "$Installed/EdenDeck.exe" -ArgumentList '--self-test' -PassThru
if (!$process.WaitForExit(120000)) { $process.Kill(); throw 'Installed self-test timed out' }
if ($process.ExitCode -ne 0) { throw 'Installed application self-test failed' }
$process = Start-Process "$Installed/unins000.exe" -ArgumentList '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART' -Wait -PassThru
if ($process.ExitCode -ne 0 -or (Test-Path "$Installed/EdenDeck.exe")) { throw 'Uninstall smoke test failed' }
$report = Get-Content dist/windows/app/payload/parity-report.json -Raw | ConvertFrom-Json
$manifest = @{
 version = '1.2.0-preview'; sourceCommit = (git rev-parse HEAD); runtime = 'win-x64 self-contained .NET 8';
 installerSHA256 = (Get-FileHash $Setup -Algorithm SHA256).Hash.ToLowerInvariant();
 profiles = $report.profiles; pages = $report.pages; actions = $report.actions; images = $report.images;
 unassignedHotkeys = $report.unassignedHotkeys.Count; automatedWindowsTests = 'synthetic OCR, matcher, bridge events, Windows bridge executable vs loopback WebSocket, profile rollback, install, installed self-test, uninstall';
 hardwareValidated = $false; nativeStreamDeckImportValidated = $false; ocrOnPhysicalWindowsValidated = $false
}
$manifest | ConvertTo-Json -Depth 5 | Set-Content dist/windows/EdenDeck-Windows-manifest.json -Encoding utf8
"$($manifest.installerSHA256)  $([IO.Path]::GetFileName($Setup))" | Set-Content dist/windows/SHA256SUMS.txt -Encoding ascii
Copy-Item dist/windows/app/self-test-result.txt dist/windows/self-test-result.txt
Copy-Item dist/windows/app/payload/parity-report.json dist/windows/parity-report.json
