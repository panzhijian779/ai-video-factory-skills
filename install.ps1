$ErrorActionPreference = "Stop"

$repoRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$skillsSrc = Join-Path $repoRoot "skills"
$skillsDst = Join-Path $HOME ".agents\skills"

if (-not (Test-Path $skillsDst)) {
    New-Item -ItemType Directory -Path $skillsDst -Force | Out-Null
}

$targetSkills = @("viral-copywriting", "alien-video-director", "viral-video-pipeline", "video-factory-master")
foreach ($s in $targetSkills) {
    $src = Join-Path $skillsSrc $s
    $dst = Join-Path $skillsDst $s
    if (Test-Path $dst) {
        Remove-Item -Path $dst -Recurse -Force
    }
    Copy-Item -Path $src -Destination $dst -Recurse -Force
    Write-Host "Installed skill: $s -> $dst"
}

$studioRoot = if ($env:AI_VIDEO_STUDIO_ROOT) { $env:AI_VIDEO_STUDIO_ROOT } else { Join-Path $HOME "AI_Video_Factory" }
foreach ($sub in @("01_IP角色库", "03_项目工程_Projects", "05_批量工厂_Factory", "00_知识库_长期进化\L3_拆片观察池_Staging", ".locks")) {
    $p = Join-Path $studioRoot $sub
    if (-not (Test-Path $p)) {
        New-Item -ItemType Directory -Path $p -Force | Out-Null
    }
}

Write-Host "`nAll 4 skills installed cleanly into $skillsDst"
Write-Host "Studio workspace initialized at $studioRoot"
Write-Host "Run stack check: python `"$skillsDst\viral-video-pipeline\scripts\run_antigravity_loop.py`" --check-stack"
