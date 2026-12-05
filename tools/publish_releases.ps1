param([Parameter(Mandatory=$true)][string]$Repository)
$ErrorActionPreference = 'Stop'
if ($Repository -notmatch '^Miguel-Jules/[A-Za-z0-9_.-]+$') { throw 'Use Miguel-Jules/repository-name.' }
Push-Location (Split-Path $PSScriptRoot -Parent)
try {
    gh auth status
    if ($LASTEXITCODE) { throw 'Sign in with gh auth login first.' }
    gh repo view $Repository --json nameWithOwner
    if ($LASTEXITCODE) { throw 'The repository must exist and be accessible.' }
    git push "https://github.com/$Repository.git" main
    if ($LASTEXITCODE) { throw 'Branch push failed; nothing will be forced.' }
    $versions = @('v0.13.0','v0.14.0','v0.15.0','v0.16.0','v0.17.0','v1.0.0')
    foreach ($version in $versions) {
        git push "https://github.com/$Repository.git" "refs/tags/$version"
        if ($LASTEXITCODE) { throw "Could not push $version." }
    }
    for ($i=0; $i -lt $versions.Count; $i++) {
        $week=13+$i
        $version=$versions[$i]
        gh release view $version --repo $Repository *> $null
        if ($LASTEXITCODE -eq 0) { Write-Host "$version already exists; preserving it."; continue }
        gh release create $version --repo $Repository --verify-tag --title "Week $week - $version" --notes-file "docs/weeks/Week_$week.md"
        if ($LASTEXITCODE) { throw "Release creation failed for $version." }
    }
    if (Test-Path 'dist/enrollment-requirement-validator-v1.0.0.zip') {
        gh release upload v1.0.0 'dist/enrollment-requirement-validator-v1.0.0.zip' 'dist/enrollment-requirement-validator-v1.0.0.zip.sha256' --repo $Repository
        if ($LASTEXITCODE) { throw 'Asset upload failed; existing release assets were preserved.' }
    }
} finally { Pop-Location }
