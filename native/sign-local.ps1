# Windows PowerShell 5.1. Sign an independent local test build without keeping a private key.
$ErrorActionPreference = 'Stop'
Set-Location (Split-Path -Parent $PSScriptRoot)
$source = (Resolve-Path 'dist\Solverse-v3-x64.msix').Path
$expected = (Get-Content dist\MSIX-SHA256SUMS.txt | Where-Object { $_ -match '  Solverse-v3-x64\.msix$' }) -split '  '
if ((Get-FileHash -LiteralPath $source).Hash -ne $expected[0]) { throw 'MSIX checksum mismatch' }
$tool = (Get-ChildItem 'C:\Program Files (x86)\Windows Kits\10\bin\*\x64\signtool.exe' | Sort-Object FullName | Select-Object -Last 1).FullName
if (!$tool) { throw 'Install Windows SDK SignTool' }
$folder = New-Item -Type Directory -Path ("build\local-" + [guid]::NewGuid().ToString("N"))
$package = Join-Path $folder.FullName 'Solverse.local.msix'
$public = Join-Path $folder.FullName 'Solverse.cer'
Copy-Item -LiteralPath $source -Destination $package
$cert = New-SelfSignedCertificate -Type Custom -Subject 'CN=Solverse' -FriendlyName 'Solverse PDF Tools local test only' -KeyUsage DigitalSignature -KeyExportPolicy NonExportable -KeyAlgorithm RSA -KeyLength 3072 -HashAlgorithm SHA256 -CertStoreLocation Cert:\CurrentUser\My -NotAfter (Get-Date).AddMonths(12) -TextExtension @('2.5.29.37={text}1.3.6.1.5.5.7.3.3','2.5.29.19={critical}{text}ca=0')
try {
    Export-Certificate -Cert $cert -FilePath $public | Out-Null
    & $tool sign /fd SHA256 /s My /sha1 $cert.Thumbprint $package
    if ($LASTEXITCODE -ne 0) { throw 'Signing failed' }
    Write-Output $folder.FullName
    Write-Output $cert.Thumbprint
    Write-Output (Get-FileHash $public).Hash
    Write-Output (Get-FileHash $package).Hash
} finally {
    Remove-Item -LiteralPath ("Cert:\CurrentUser\My\" + $cert.Thumbprint) -DeleteKey -Force
}
