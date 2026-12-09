# Verify final, already signed Windows artifacts. Never signs or changes files.
param(
    [Parameter(Mandatory)][string[]]$Path,
    [Parameter(Mandatory)][ValidatePattern('^[A-Fa-f0-9]{40}$')][string]$ApprovedSignerThumbprint
)
$ErrorActionPreference = 'Stop'
foreach ($file in $Path) {
    $resolved = (Resolve-Path -LiteralPath $file).Path
    $signature = Get-AuthenticodeSignature -LiteralPath $resolved
    if ($signature.Status -ne 'Valid' -or -not $signature.SignerCertificate -or
        $signature.SignerCertificate.Thumbprint -ne $ApprovedSignerThumbprint -or
        -not $signature.TimeStamperCertificate) {
        throw "Missing, invalid, unapproved or untimestamped signature: $resolved"
    }
    Write-Host "Verified approved Authenticode signature and timestamp: $resolved"
    Get-FileHash -LiteralPath $resolved -Algorithm SHA256
}
