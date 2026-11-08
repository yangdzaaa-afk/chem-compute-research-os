param(
    [string]$RepoRoot = "",
    [string]$CodexSkillsRoot = (Join-Path -Path $env:USERPROFILE -ChildPath ".codex\skills")
)

$ErrorActionPreference = "Stop"

if (-not $RepoRoot) {
    $RepoRoot = (Resolve-Path -LiteralPath (Join-Path -Path $PSScriptRoot -ChildPath "..")).Path
}
$RepoRoot = [System.IO.Path]::GetFullPath($RepoRoot)
$sourceRoot = Join-Path -Path $RepoRoot -ChildPath ".codex\skills"
$CodexSkillsRoot = [System.IO.Path]::GetFullPath($CodexSkillsRoot)
$skillNames = @(
    "chem-real-compute-orchestration",
    "vasp-calculation-brain",
    "chem-vasp-real-compute-runbook",
    "chem-gaussian-real-compute-runbook",
    "chem-md-real-compute-runbook",
    "chem-ml-real-compute-runbook"
)

if (-not (Test-Path -LiteralPath $sourceRoot -PathType Container)) {
    throw "Project Chem Skill source root is missing: $sourceRoot"
}
[System.IO.Directory]::CreateDirectory($CodexSkillsRoot) | Out-Null

$synced = @()
foreach ($skillName in $skillNames) {
    $source = Join-Path -Path $sourceRoot -ChildPath $skillName
    $target = Join-Path -Path $CodexSkillsRoot -ChildPath $skillName
    $sourceSkill = Join-Path -Path $source -ChildPath "SKILL.md"
    if (-not (Test-Path -LiteralPath $sourceSkill -PathType Leaf)) {
        throw "Project Skill is missing SKILL.md: $sourceSkill"
    }
    [System.IO.Directory]::CreateDirectory($target) | Out-Null
    if ($skillName -eq "vasp-calculation-brain") {
        Get-ChildItem -LiteralPath $source -Force | Copy-Item -Destination $target -Recurse -Force
    } else {
        Copy-Item -LiteralPath $sourceSkill -Destination (Join-Path -Path $target -ChildPath "SKILL.md") -Force
    }
    $synced += [pscustomobject]@{
        skill = $skillName
        source = $source
        target = $target
    }
}

[pscustomobject]@{
    status = "synced"
    source_root = $sourceRoot
    codex_skills_root = $CodexSkillsRoot
    skill_count = $synced.Count
    skills = $synced
} | ConvertTo-Json -Depth 4
