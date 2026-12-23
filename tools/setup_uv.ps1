param(
    [Parameter(Mandatory = $true)]
    [string]$Destination
)

$ErrorActionPreference = 'Stop'
$architecture = $env:PROCESSOR_ARCHITEW6432
if (-not $architecture) { $architecture = $env:PROCESSOR_ARCHITECTURE }
$platform = switch ($architecture) {
    'AMD64' { 'win_amd64' }
    'ARM64' { 'win_arm64' }
    'x86'   { 'win32' }
    default { throw "Không có gói uv cho kiến trúc $architecture." }
}

$version = '0.12.24'
$metadata = Invoke-RestMethod -Uri "https://pypi.org/pypi/uv/$version/json" -TimeoutSec 30
$wheel = $metadata.urls | Where-Object { $_.filename -eq "uv-$version-py3-none-$platform.whl" }
if (-not $wheel) { throw "Không tìm thấy uv $version cho $platform." }

$directory = [IO.Directory]::CreateDirectory($Destination).FullName
$token = [guid]::NewGuid().ToString('N')
$download = Join-Path $directory "$token.whl"
$pending = Join-Path $directory "$token.exe"
$target = Join-Path $directory 'uv.exe'

try {
    Invoke-WebRequest -UseBasicParsing -Uri $wheel.url -OutFile $download -TimeoutSec 120
    $sha256 = [Security.Cryptography.SHA256]::Create()
    try {
        $stream = [IO.File]::OpenRead($download)
        try {
            $digest = [BitConverter]::ToString($sha256.ComputeHash($stream)).Replace('-', '')
        } finally {
            $stream.Dispose()
        }
    } finally {
        $sha256.Dispose()
    }
    if ($digest -ne $wheel.digests.sha256) {
        throw 'Tệp cài uv tải về không khớp mã kiểm tra SHA256.'
    }

    Add-Type -AssemblyName System.IO.Compression.FileSystem
    $archive = [IO.Compression.ZipFile]::OpenRead($download)
    try {
        $entry = $archive.GetEntry("uv-$version.data/scripts/uv.exe")
        if (-not $entry) { throw 'Gói tải về thiếu uv.exe.' }
        [IO.Compression.ZipFileExtensions]::ExtractToFile($entry, $pending)
    } finally {
        $archive.Dispose()
    }

    if (-not (Test-Path -LiteralPath $target -PathType Leaf)) {
        try {
            [IO.File]::Move($pending, $target)
        } catch [IO.IOException] {
            if (-not (Test-Path -LiteralPath $target -PathType Leaf)) { throw }
        }
    }
} finally {
    foreach ($file in @($download, $pending)) {
        if (Test-Path -LiteralPath $file -PathType Leaf) {
            Remove-Item -LiteralPath $file
        }
    }
}
