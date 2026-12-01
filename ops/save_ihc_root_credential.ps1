$ErrorActionPreference = 'Stop'
$storeDir = Join-Path $env:LOCALAPPDATA 'AVRescue\Credentials'
$storePath = Join-Path $storeDir 'ihc-root-130.49.173.150.xml'
$statusPath = Join-Path $PSScriptRoot 'save_ihc_root_credential.status'
if (Test-Path -LiteralPath $statusPath) { Remove-Item -LiteralPath $statusPath -Force }

Write-Host 'AV Rescue: save the IHC root password in Windows DPAPI storage.'
Write-Host 'It will not be written in plain text or saved in the Git repository.'
try {
    $secret = Read-Host -AsSecureString -Prompt 'IHC VPS 130.49.173.150: enter the NEW root password'
    $credential = New-Object System.Management.Automation.PSCredential ('root', $secret)
    if ($null -eq $secret -or $credential.Password.Length -eq 0) {
        throw 'Cancelled or empty credential'
    }
    New-Item -ItemType Directory -Path $storeDir -Force | Out-Null
    $credential | Export-Clixml -LiteralPath $storePath -Force
    $acl = Get-Acl -LiteralPath $storePath
    $acl.SetAccessRuleProtection($true, $false)
    foreach ($sid in @([Security.Principal.WindowsIdentity]::GetCurrent().User.Value, 'S-1-5-18', 'S-1-5-32-544')) {
        $identity = New-Object System.Security.Principal.SecurityIdentifier($sid)
        $rule = New-Object System.Security.AccessControl.FileSystemAccessRule($identity, [Security.AccessControl.FileSystemRights]::FullControl, [Security.AccessControl.AccessControlType]::Allow)
        $acl.SetAccessRule($rule)
    }
    Set-Acl -LiteralPath $storePath -AclObject $acl
    $check = Import-Clixml -LiteralPath $storePath
    if ($check.UserName -ne 'root' -or $check.Password.Length -eq 0) {
        throw 'Encrypted credential verification failed'
    }
    Set-Content -LiteralPath $statusPath -Value 'SUCCESS' -NoNewline
    Write-Host "Encrypted credential saved to $storePath"
} catch {
    Set-Content -LiteralPath $statusPath -Value "FAILED: $($_.Exception.Message)" -NoNewline
    Write-Host $_.Exception.Message
}
Write-Host 'You may close this window.'
