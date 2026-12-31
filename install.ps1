# Installs uv if it is missing and starts the guided setup of vidhi. Git is not needed for this.
$version = if ($env:VIDHI_VERSION) { $env:VIDHI_VERSION } else { '0.3.0' }
$archive = if ($env:VIDHI_ARCHIVE) { $env:VIDHI_ARCHIVE } else { "https://github.com/rsoman/vidhi-ai/archive/refs/tags/v$version.tar.gz" }
$env:Path = "$HOME\.local\bin;$env:Path"

if (-not (Get-Command uvx -ErrorAction SilentlyContinue)) {
    powershell -ExecutionPolicy ByPass -Command "irm https://astral.sh/uv/install.ps1 | iex"
}
uvx --from $archive init
