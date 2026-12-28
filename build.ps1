$ErrorActionPreference = 'Stop'
$python = (Get-Command python -ErrorAction Stop).Source
$buildDependencies = Join-Path $PSScriptRoot 'work\build-dependencies'
& $python -m pip install --upgrade --target $buildDependencies -r requirements-dev.txt
if ($LASTEXITCODE -ne 0) { throw 'Falha ao instalar dependências de build.' }
& $python -m unittest discover -s tests -v
if ($LASTEXITCODE -ne 0) { throw 'Os testes falharam; o pacote não será criado.' }
$escapedDependencies = $buildDependencies.Replace("'", "''")
$pyInstaller = @"
import sys
sys.path.insert(0, r'$escapedDependencies')
import PyInstaller.__main__
PyInstaller.__main__.run(['--noconfirm','--clean','--onefile','--windowed','--name','LiveLoop','--distpath','outputs','--workpath','work/pyinstaller','liveloop/__main__.py'])
"@
& $python -c $pyInstaller
if ($LASTEXITCODE -ne 0) { throw 'Falha ao compilar LiveLoop.exe.' }
$iscc = Join-Path $env:LOCALAPPDATA 'Programs\Inno Setup 6\ISCC.exe'
if (-not (Test-Path -LiteralPath $iscc)) { throw 'Inno Setup 6 não encontrado.' }
& $iscc /Qp installer\LiveLoop.iss
if ($LASTEXITCODE -ne 0) { throw 'Falha ao criar o instalador.' }
Compress-Archive -Path @('liveloop','tests','tools','docs','assets\avatar','game\liveloop-platformer','installer','README.md','pyproject.toml','requirements-dev.txt','build.ps1','run.ps1') -DestinationPath 'outputs\LiveLoop-0.4.0-Source.zip' -CompressionLevel Optimal -Force
Write-Host 'Aplicativo criado em outputs\LiveLoop-Setup-0.4.0.exe'
