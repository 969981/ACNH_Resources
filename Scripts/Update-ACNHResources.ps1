param(
    [Parameter(Mandatory=$true)][string]$OldRomFS,
    [Parameter(Mandatory=$true)][string]$NewRomFS,
    [Parameter(Mandatory=$true)][string]$OldVersion,
    [Parameter(Mandatory=$true)][string]$NewVersion,
    [Parameter(Mandatory=$true)][string]$Output,
    [Parameter(Mandatory=$true)][string]$Cache,
    [Parameter(Mandatory=$true)][string]$Wimgt,
    [string]$Python = "python"
)
$ErrorActionPreference = "Stop"
$repo = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$old = (Resolve-Path $OldRomFS).Path
$new = (Resolve-Path $NewRomFS).Path
$decoder = (Resolve-Path $Wimgt).Path
$out = [IO.Path]::GetFullPath($Output)
$cacheDir = [IO.Path]::GetFullPath($Cache)
function Invoke-Python([string[]]$Arguments) {
    & $Python @Arguments
    if ($LASTEXITCODE -ne 0) { throw "Python stage failed: $($Arguments[0]) (exit $LASTEXITCODE)" }
}
# Validate before creating output; keep all historical source trees unchanged.
function Test-Within([string]$Child,[string]$Parent) {
    $p = $Parent.TrimEnd([char[]]@('\','/'))
    return $Child.Equals($p,[StringComparison]::OrdinalIgnoreCase) -or $Child.StartsWith($p + [IO.Path]::DirectorySeparatorChar,[StringComparison]::OrdinalIgnoreCase)
}
foreach ($p in @($repo,$old,$new)) {
    foreach ($d in @($out,$cacheDir)) {
        if ((Test-Within $d $p) -or (Test-Within $p $d)) { throw "Output/cache overlaps source: $d" }
    }
}
if ((Test-Within $out $cacheDir) -or (Test-Within $cacheDir $out)) { throw "Output/cache overlap" }
if (Test-Path $out) { throw "Output must be a new directory" }
New-Item -ItemType Directory -Path $out | Out-Null
$history = Join-Path $out "historical.json"
$audit = Join-Path $out "audit"
Invoke-Python @((Join-Path $PSScriptRoot "resource_upgrade_legacy_images.py"),"--repo",$repo,"--romfs",$new,"--audit-only","--report",$history)
Invoke-Python @((Join-Path $PSScriptRoot "resource_upgrade_pipeline.py"),"--old-romfs",$old,"--new-romfs",$new,"--old-version",$OldVersion,"--new-version",$NewVersion,"--historical-report",$history,"--out",$audit)
Invoke-Python @((Join-Path $PSScriptRoot "resource_upgrade_catalog.py"),"--old-romfs",$old,"--new-romfs",$new,"--version",$NewVersion,"--out",(Join-Path $out "catalog"))
Invoke-Python @((Join-Path $PSScriptRoot "resource_upgrade_item_metadata.py"),"--old-romfs",$old,"--new-romfs",$new,"--version",$NewVersion,"--catalog",(Join-Path $out "catalog/catalog.sqlite3"),"--out",(Join-Path $out "item-metadata"))
Invoke-Python @((Join-Path $PSScriptRoot "resource_upgrade_villager_metadata.py"),"--old-romfs",$old,"--new-romfs",$new,"--version",$NewVersion,"--catalog",(Join-Path $out "catalog/catalog.sqlite3"),"--history",$history,"--out",(Join-Path $out "villager-metadata"))
Invoke-Python @((Join-Path $PSScriptRoot "resource_upgrade_npc_text.py"),"--catalog",(Join-Path $out "catalog/catalog.sqlite3"),"--version",$NewVersion,"--out",(Join-Path $out "npc-text"))
Invoke-Python @((Join-Path $PSScriptRoot "resource_upgrade_named_metadata.py"),"--item",(Join-Path $out "item-metadata/item_metadata.sqlite3"),"--npc",(Join-Path $out "villager-metadata/villager_metadata.sqlite3"),"--version",$NewVersion,"--out",(Join-Path $out "named-metadata"))
Invoke-Python @((Join-Path $PSScriptRoot "resource_upgrade_enum_metadata.py"),"--old-romfs",$old,"--new-romfs",$new,"--catalog",(Join-Path $out "catalog/catalog.sqlite3"),"--version",$NewVersion,"--out",(Join-Path $out "enum-metadata"))
Invoke-Python @((Join-Path $PSScriptRoot "resource_upgrade_remake_preference.py"),"--old-romfs",$old,"--new-romfs",$new,"--catalog",(Join-Path $out "catalog/catalog.sqlite3"),"--version",$NewVersion,"--out",(Join-Path $out "remake-preference"))
Invoke-Python @((Join-Path $PSScriptRoot "resource_upgrade_full_metadata.py"),"--item",(Join-Path $out "item-metadata/item_metadata.sqlite3"),"--npc",(Join-Path $out "villager-metadata/villager_metadata.sqlite3"),"--version",$NewVersion,"--out",(Join-Path $out "metadata-full"))
Invoke-Python @((Join-Path $PSScriptRoot "resource_upgrade_execute_images.py"),"--romfs",$new,"--repo",$repo,"--audit",$audit,"--out",(Join-Path $out "images"),"--cache",$cacheDir,"--wimgt",$decoder)
Write-Host "All selected stages completed. Review manifests before publishing."
