# Install or update the app on Windows 11, or 10 version 21H2 or newer. NOT TESTED ON WINDOWS YET.
#   irm https://raw.githubusercontent.com/mdelgert/personal-assistant/main/scripts/get-windows.ps1 | iex
# It makes an Ubuntu of its own in WSL 2 and runs get-docker.sh there, which installs Docker, Ollama
# and the app. It doesn't touch Docker Desktop or another Linux. See docs/WINDOWS.md.
#
# Runs in Windows PowerShell 5.1: ASCII only, no "exit", which would close the window, and no double
# quotes in arguments to wsl.exe, which 5.1 drops.

function Invoke-Wsl([string[]]$Arguments) {
  # 5.1 makes an error of whatever a program writes to stderr. Only its exit code counts.
  $ErrorActionPreference = 'Continue'
  & wsl.exe @Arguments
}

function Test-Distro([string]$Name) {
  $ErrorActionPreference = 'Continue'
  $names = $null | & wsl.exe --list --quiet 2>$null
  return ($LASTEXITCODE -eq 0) -and (@($names | ForEach-Object { "$_".Trim() }) -contains $Name)
}

function Install-PersonalAssistant {
  $ErrorActionPreference = 'Stop'
  $distro = 'personal-assistant'
  $url = 'http://localhost:8710'
  $script = 'https://raw.githubusercontent.com/mdelgert/personal-assistant/main/scripts/get-docker.sh'
  $before = $env:WSL_UTF8
  $env:WSL_UTF8 = '1' # wsl.exe prints UTF-16 otherwise
  try {
    if ($env:PROCESSOR_ARCHITECTURE -eq 'ARM64') { throw 'This needs an Intel or AMD processor.' }
    if ([Environment]::OSVersion.Version.Build -lt 19044) { throw 'Run Windows Update first: this Windows is too old.' }

    $ErrorActionPreference = 'Continue'
    $null | & wsl.exe --version 2>$null | Out-Null
    $ready = $LASTEXITCODE -eq 0
    $ErrorActionPreference = 'Stop'
    if (-not $ready) {
      if ((Read-Host 'Install WSL 2, the part of Windows that runs Linux? It asks for administrator rights. [y/N]') -notmatch '^\s*y') {
        throw 'Nothing was installed.'
      }
      Start-Process wsl.exe -ArgumentList '--install --no-distribution' -Verb RunAs -Wait
      Write-Host 'Restart Windows, then run this command again.' -ForegroundColor Yellow
      return
    }

    if (-not (Test-Distro $distro)) {
      Write-Host "This makes an Ubuntu named $distro, with Docker, Ollama, a language model and the app."
      if ((Read-Host 'It downloads about 10 GB. Continue? [y/N]') -notmatch '^\s*y') { throw 'Nothing was installed.' }
      Invoke-Wsl @('--install', 'Ubuntu-24.04', '--name', $distro, '--no-launch', '--version', '2')
      if ($LASTEXITCODE -or -not (Test-Distro $distro)) {
        throw 'Ubuntu did not install; the reason is above. Try "wsl --update", then run this again.'
      }
    }
    $init = Invoke-Wsl @('-d', $distro, '-u', 'root', '--exec', 'cat', '/proc/1/comm')
    if ("$init".Trim() -ne 'systemd') { # it starts Docker and Ollama
      Invoke-Wsl @('-d', $distro, '-u', 'root', '--exec', 'sh', '-c', 'printf ''[boot]\nsystemd=true\n'' >>/etc/wsl.conf')
      Invoke-Wsl @('--terminate', $distro) | Out-Null
    }

    # Only Linux folders: those of Windows could bring in Docker Desktop's "docker".
    $path = 'PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin:/usr/lib/wsl/lib'
    $run = 'set -e; apt-get update -qq; apt-get install -y -qq curl zstd >/dev/null; ' +
      'file=$(mktemp); curl -fsSL $0 -o $file; bash $file --yes --no-open'
    Invoke-Wsl @('-d', $distro, '-u', 'root', '--cd', '/root', '--exec', 'env', $path, 'bash', '-c', $run, $script)
    if ($LASTEXITCODE) { throw 'The app did not install; the reason is above. Running this again carries on.' }

    # WSL stops a Linux in which only services run, so the shortcut holds it open.
    $keep = "-d $distro -u root --exec flock -n /run/keep-open sleep infinity"
    $start = Join-Path $env:LOCALAPPDATA 'personal-assistant-start.ps1'
    @"
Start-Process wsl.exe -ArgumentList '$keep' -WindowStyle Hidden
foreach (`$i in 1..90) {
  try { Invoke-WebRequest '$url/api/health' -UseBasicParsing -TimeoutSec 3 | Out-Null; break } catch { Start-Sleep 1 }
}
Start-Process '$url'
"@ | Set-Content $start -Encoding ASCII
    $link = (New-Object -ComObject WScript.Shell).CreateShortcut(
      (Join-Path ([Environment]::GetFolderPath('Desktop')) 'Personal assistant.lnk'))
    $link.TargetPath = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
    $link.Arguments = "-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$start`""
    $link.Save()
    Write-Host "Ready: $url. The shortcut on the desktop starts it, also after restarting Windows."
    & ([scriptblock]::Create((Get-Content $start -Raw)))
  } catch {
    Write-Host $_.Exception.Message -ForegroundColor Red
  } finally {
    $env:WSL_UTF8 = $before
  }
}

Install-PersonalAssistant
