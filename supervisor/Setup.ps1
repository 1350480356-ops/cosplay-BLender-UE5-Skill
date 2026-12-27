#requires -Version 7.2
<#
Prepare compiles and checks a disposable distribution folder only.
Install requires a Windows administrator and explicit -Install. No image or model call.
Upgrade is limited to a compatible existing isolated service. It never re-enrolls.
#>
[CmdletBinding(DefaultParameterSetName='Prepare')]
param(
 [Parameter(Mandatory,ParameterSetName='Install')][switch] $Install,
 [Parameter(Mandatory,ParameterSetName='Upgrade')][switch] $Upgrade,
 [Parameter(Mandatory,ParameterSetName='Prepare')][switch] $Prepare,
 [Parameter(ParameterSetName='Prepare')][string] $Output,
 [Parameter(ParameterSetName='Install')][Parameter(ParameterSetName='Prepare')][string] $Dependencies
)

$ErrorActionPreference='Stop'
Set-StrictMode -Version Latest
if (-not $IsWindows -or -not [Environment]::Is64BitProcess -or [Runtime.InteropServices.RuntimeInformation]::OSArchitecture -ne 'X64') {
    throw 'This installer supports x64 Windows with 64-bit PowerShell 7.2+.'
}
$package=[IO.Directory]::GetParent($PSScriptRoot).FullName
$program=Join-Path ([Environment]::GetFolderPath('ProgramFiles')) 'COSBackplateLab'
$bin=Join-Path $program 'Issuer'
$broker=Join-Path $bin 'CosBlindIssuer.exe'
$policy=Join-Path $program 'reviewers.json'
$data=Join-Path ([Environment]::GetFolderPath('CommonApplicationData')) 'COSBackplateLab'
$name='CosBlindIssuer'
$userId=[Security.Principal.WindowsIdentity]::GetCurrent().User
$principal=[Security.Principal.WindowsPrincipal]::new([Security.Principal.WindowsIdentity]::GetCurrent())
$admins=[Security.Principal.SecurityIdentifier]::new([Security.Principal.WellKnownSidType]::BuiltinAdministratorsSid,$null).Value
$systemId=[Security.Principal.SecurityIdentifier]::new([Security.Principal.WellKnownSidType]::LocalSystemSid,$null).Value
$users=[Security.Principal.SecurityIdentifier]::new([Security.Principal.WellKnownSidType]::BuiltinUsersSid,$null).Value
$operatorId=$userId.Value
$engineCmd=Join-Path ([Environment]::SystemDirectory) 'sc.exe'
$knownFiles=[ordered]@{
    'scripts\review_identity.py'='scripts\review_identity.py'
    'scripts\transport.py'='supervisor\transport.py'
    'scripts\visual.py'='supervisor\visual.py'
    'scripts\issuer.py'='supervisor\issuer.py'
}
$protocolFiles=[ordered]@{
    'scripts\blind.py'='scripts\blind.py'
    'scripts\blind_rules.py'='scripts\blind_rules.py'
    'references\reviewer-brief.md'='references\reviewer-brief.md'
    'references\visual-mandate.md'='references\visual-mandate.md'
    'assets\photo-bench\index.json'='assets\photo-bench\index.json'
    'LICENSE'='LICENSE'
    'NOTICE.md'='NOTICE.md'
}
1..28 | ForEach-Object {
    $rel='assets\photo-bench\PH{0:D2}.jpg' -f $_
    $protocolFiles[$rel]=$rel
}

function Confirm-PlainPath([string]$Path) {
    $p=Get-Item -LiteralPath $Path -Force
    if ($p.FullName -ne [IO.Path]::GetFullPath($Path)) {throw "Unexpected path $Path"}
    while ($null -ne $p) {
        if (($p.Attributes -band [IO.FileAttributes]::ReparsePoint) -ne 0) {throw "Supply a directory without junctions or symlinks: $Path"}
        if ($p -is [IO.DirectoryInfo]) {$p=$p.Parent} else {$p=$p.Directory}
    }
}
function Confirm-SameFile([string]$A,[string]$B) {
    if ((Get-FileHash -LiteralPath $A).Hash -ne (Get-FileHash -LiteralPath $B).Hash) {throw "File mismatch $B"}
}
function New-OnlyDirectory([string]$Location) {
    if (Test-Path -LiteralPath $Location) {throw "Preserving existing directory $Location"}
    Confirm-PlainPath ([IO.Path]::GetDirectoryName($Location))
    $null=New-Item -ItemType Directory -Path $Location -ErrorAction Stop
    Confirm-PlainPath $Location
}
function New-SecuredDirectory([string]$Location,[hashtable]$Rights) {
    New-OnlyDirectory $Location
    $acl=Get-Acl -LiteralPath $Location
    $acl.SetAccessRuleProtection($true,$false)
    foreach($pair in $Rights.GetEnumerator()) {
        $identity=[Security.Principal.SecurityIdentifier]::new([string]$pair.Key)
        $rule=[Security.AccessControl.FileSystemAccessRule]::new($identity,[Security.AccessControl.FileSystemRights]$pair.Value,
            [Security.AccessControl.InheritanceFlags]'ContainerInherit,ObjectInherit',
            [Security.AccessControl.PropagationFlags]::None,[Security.AccessControl.AccessControlType]::Allow)
        $acl.AddAccessRule($rule)
    }
    Set-Acl -LiteralPath $Location -AclObject $acl
}
function Invoke-ServiceSetup {
    & $engineCmd @args | Out-Null
    if($LASTEXITCODE -ne 0){throw "Windows service operation failed ($LASTEXITCODE)"}
}
function Copy-Payload([string]$To,[System.Collections.IDictionary]$Map) {
    foreach($rel in $Map.Keys) {
        $src=Join-Path $package $Map[$rel]
        $dst=Join-Path $To $rel
        Confirm-PlainPath $src
        [IO.File]::Copy($src,$dst,$false)
        Confirm-SameFile $src $dst
    }
}
function Confirm-Runtime([string]$Folder) {
    & (Join-Path $Folder 'runtime\python.exe') -I -B -X utf8 -c "from PIL import Image;import transport,visual,issuer,review_identity,blind_rules;assert len(blind_rules.catalog())==28 and issuer.MODE==review_identity.MODE;print('REVIEW_RUNTIME_OK',issuer.MODE)"
    if($LASTEXITCODE -ne 0){throw 'Review runtime preflight failed'}
}
function Expand-PinnedDependency([string]$Filename,[string]$Url,[string]$Digest,[string]$To) {
    if ($Dependencies) {
        $file=Join-Path ([IO.Path]::GetFullPath($Dependencies)) $Filename
        Confirm-PlainPath $file
        $bytes=[IO.File]::ReadAllBytes($file)
    } else {
        $http=[Net.Http.HttpClient]::new()
        try {$bytes=$http.GetByteArrayAsync($Url).GetAwaiter().GetResult()} finally {$http.Dispose()}
    }
    if ([Convert]::ToHexString([Security.Cryptography.SHA256]::HashData($bytes)) -ne $Digest){throw "Unverified archive $Filename"}
    $stream=[IO.MemoryStream]::new($bytes,$false)
    $zip=[IO.Compression.ZipArchive]::new($stream,[IO.Compression.ZipArchiveMode]::Read)
    try {[IO.Compression.ZipFileExtensions]::ExtractToDirectory($zip,$To,$false)}
    finally {$zip.Dispose();$stream.Dispose()}
}
function New-Program([string]$Folder) {
    foreach($d in 'scripts','references','assets','assets\photo-bench','runtime'){
        New-OnlyDirectory (Join-Path $Folder $d)
    }
    Copy-Payload $Folder $protocolFiles
    Copy-Payload $Folder $knownFiles
    $runtime=Join-Path $Folder 'runtime'
    Expand-PinnedDependency 'python-3.12.10-embed-amd64.zip' 'https://www.python.org/ftp/python/3.12.10/python-3.12.10-embed-amd64.zip' '4acbed6dd1c744b0376e3b1cf57ce906f9dc9e95e68824584c8099a63025a3c3' $runtime
    Expand-PinnedDependency 'pillow-13.0.0-cp312-cp312-win_amd64.whl' 'https://files.pythonhosted.org/packages/ff/cd/73a79ecdc822076002eb24b5e1e4a530b0bb5310fcb6d239abbec877110b/pillow-13.0.0-cp312-cp312-win_amd64.whl' 'ff3fe9eb621fbb9db4c4be33ab946f6bac5f98ab50ca8d3260503653656c961b' $runtime
    [IO.File]::WriteAllLines((Join-Path $runtime 'python312._pth'),[string[]]@('python312.zip','.','../scripts'),[Text.Encoding]::ASCII)
    $compiler=Join-Path ([Environment]::GetFolderPath('Windows')) 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
    $exe=Join-Path $Folder 'CosBlindIssuer.exe'
    $source=Join-Path $PSScriptRoot 'Bridge.cs'
    Confirm-PlainPath $source
    & $compiler /nologo /target:exe /platform:x64 /optimize+ /debug- /r:System.ServiceProcess.dll "/out:$exe" "$source"
    if($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath $exe -PathType Leaf)) {throw 'Bridge compilation failed'}
    Confirm-Runtime $Folder
}

if($Prepare) {
    $dest=if($Output){[IO.Path]::GetFullPath($Output)}else{Join-Path ([IO.Path]::GetTempPath()) ('cos-preflight-'+[guid]::NewGuid().ToString('N'))}
    if ($dest.StartsWith($package+'\',[StringComparison]::OrdinalIgnoreCase) -or $dest.StartsWith($program,[StringComparison]::OrdinalIgnoreCase) -or $dest.StartsWith($data,[StringComparison]::OrdinalIgnoreCase)) {throw 'Choose a separate, new staging folder'}
    New-OnlyDirectory $dest
    New-Program $dest
    Write-Output "PREPARED_ONLY $dest"
    return
}
if(-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {throw 'Install and Upgrade require a supervising Windows administrator.'}
if(-not (Test-Path -LiteralPath (Join-Path ([Environment]::SystemDirectory) 'OpenSSH\ssh-keygen.exe') -PathType Leaf)) {throw 'Install the Windows OpenSSH client first'}

function Confirm-ServiceIdentity {
    $service=Get-CimInstance -ClassName Win32_Service -Filter "Name='CosBlindIssuer'"
    if (-not $service -or $service.StartName -ne "NT SERVICE\$name" -or
        $service.PathName.Trim('"') -ne $broker -or $service.StartMode -ne 'Manual') {
        throw 'No compatible dedicated review service. Preserve the existing configuration.'
    }
    foreach($p in $program,$bin,$broker,(Join-Path $bin 'scripts'),(Join-Path $bin 'operator.sid')) {
        Confirm-PlainPath $p
    }
    if ([IO.File]::ReadAllText((Join-Path $bin 'operator.sid')).Trim() -ne $operatorId) {
        throw 'Please use the original registered operator.'
    }
}
if ($Upgrade) {
    Confirm-ServiceIdentity
    Confirm-PlainPath $policy
    $before=(Get-FileHash -LiteralPath $policy).Hash
    foreach($rel in $protocolFiles.Keys) {
        if($rel -in @('LICENSE','NOTICE.md')) {continue}
        $installed=Join-Path $bin $rel
        Confirm-PlainPath $installed
        Confirm-SameFile $installed (Join-Path $package $protocolFiles[$rel])
    }
    if ((Get-Service -Name $name).Status -ne 'Stopped') {throw 'Wait for the on-demand service to exit. Do not stop a review.'}
    $pending=@()
    foreach($rel in $knownFiles.Keys) {
        $src=Join-Path $package $knownFiles[$rel]
        $dst=Join-Path $bin $rel
        Confirm-PlainPath $src
        if (Test-Path -LiteralPath $dst) {
            Confirm-PlainPath $dst
            if ((Get-FileHash -LiteralPath $src).Hash -eq (Get-FileHash -LiteralPath $dst).Hash) {continue}
        } elseif ($rel -ne 'scripts\review_identity.py') {throw 'Unknown service version'}
        $pending+=[pscustomobject]@{From=$src;To=$dst;Present=(Test-Path -LiteralPath $dst);Rel=$rel}
    }
    if(!$pending.Count) {
        Confirm-Runtime $bin
        Write-Output 'ALREADY_CURRENT'
        return
    }
    $archive=Join-Path $bin ('previous-'+[guid]::NewGuid().ToString('N'))
    New-OnlyDirectory $archive
    $done=@()
    try {
        foreach($item in $pending){
            if ((Get-Service -Name $name).Status -ne 'Stopped') {throw 'A review has started'}
            $saved=Join-Path $archive ([IO.Path]::GetFileName($item.To))
            if ($item.Present) {
                [IO.File]::Copy($item.To,$saved,$false)
                Confirm-SameFile $item.To $saved
            }
            $temp=$item.To+'.'+[guid]::NewGuid().ToString('N')+'.pending'
            [IO.File]::Copy($item.From,$temp,$false)
            Confirm-SameFile $item.From $temp
            [IO.File]::Move($temp,$item.To,$item.Present)
            $done+=$item
        }
        Confirm-Runtime $bin
        if ($before -ne (Get-FileHash -LiteralPath $policy).Hash) {throw 'Policy changed during upgrade'}
    } catch {
        foreach($item in $done) {
            if ($item.Present) {
                $saved=Join-Path $archive ([IO.Path]::GetFileName($item.To))
                [IO.File]::Copy($saved,$item.To,$true)
                Confirm-SameFile $saved $item.To
            }
        }
        throw
    }
    Write-Output "UPGRADED   Saved previous code in $archive"
    return
}

if (!$Install) {throw 'Choose Prepare, Install or Upgrade.'}
foreach($p in $program,$data,"HKLM:\SYSTEM\CurrentControlSet\Services\$name") {
    if(Test-Path -LiteralPath $p){throw "Existing installation or configuration at $p. Do not delete it. Check Upgrade or contact the supervisor."}
}
$desktop=Get-AppxPackage -Name OpenAI.Codex | Sort-Object Version -Descending | Select-Object -First 1
if (-not $desktop){throw 'Install the official Windows Codex desktop package first.'}
$desktopFile=Join-Path $desktop.InstallLocation 'app\resources\codex.exe'
$sig=Get-AuthenticodeSignature -LiteralPath $desktopFile
if ($sig.Status -ne 'Valid' -or $sig.SignerCertificate.Subject -notmatch 'CN=.{0,2}OpenAI'){throw 'Unable to verify Codex desktop'}
$programRead=@{$admins='FullControl'; $systemId='FullControl'; $users='ReadAndExecute'}
New-SecuredDirectory $program $programRead
New-SecuredDirectory $bin $programRead
New-Program $bin
[IO.File]::WriteAllText((Join-Path $bin 'operator.sid'),$operatorId,[Text.Encoding]::ASCII)
Invoke-ServiceSetup create $name binPath= ('"'+$broker+'"') type= own start= demand obj= "NT SERVICE\$name" DisplayName= 'COS Backplate Lab - Independent Review'
Invoke-ServiceSetup description $name 'On-demand anonymous Codex visual review and separate signing.'
Invoke-ServiceSetup privs $name SeChangeNotifyPrivilege
Invoke-ServiceSetup sidtype $name unrestricted
Confirm-ServiceIdentity
$serviceId=([Security.Principal.NTAccount]::new('NT SERVICE',$name)).Translate([Security.Principal.SecurityIdentifier]).Value
foreach($path in $program,$bin){
    $acl=Get-Acl -LiteralPath $path
    $acl.AddAccessRule([Security.AccessControl.FileSystemAccessRule]::new(
        [Security.Principal.SecurityIdentifier]::new($serviceId),
        [Security.AccessControl.FileSystemRights]::ReadAndExecute,
        [Security.AccessControl.InheritanceFlags]'ContainerInherit,ObjectInherit',
        [Security.AccessControl.PropagationFlags]::None,[Security.AccessControl.AccessControlType]::Allow))
    Set-Acl -LiteralPath $path -AclObject $acl
}
$baseAcl=@{$admins='FullControl';$systemId='FullControl';$serviceId='ReadAndExecute';$operatorId='ReadAndExecute'}
$signAcl=@{$systemId='FullControl';$serviceId='FullControl'}
$stateAcl=@{$admins='FullControl';$systemId='FullControl';$serviceId='Modify';$operatorId='ReadAndExecute'}
$clientAcl=@{$admins='FullControl';$systemId='FullControl';$operatorId='Modify'}
New-SecuredDirectory $data $baseAcl
New-SecuredDirectory (Join-Path $data 'state') $stateAcl
New-SecuredDirectory (Join-Path $data 'work') $baseAcl
New-SecuredDirectory (Join-Path $data 'work\Session') $clientAcl
New-SecuredDirectory (Join-Path $data 'work\Private') $signAcl
New-SecuredDirectory (Join-Path $data 'vault') $signAcl
# The operator can start and query this on-demand service. The private identity owns signing.
$descriptor=(& $engineCmd sdshow $name | Where-Object {$_.StartsWith('D:')} | Select-Object -First 1)
if (-not $descriptor){throw 'Service descriptor unavailable'}
$entry="(A;;LCRP;;;$operatorId)"
$offset=$descriptor.IndexOf('S:')
$newDescriptor=if ($offset -lt 0){$descriptor+$entry}else{$descriptor.Insert($offset,$entry)}
Invoke-ServiceSetup sdset $name $newDescriptor
# This privileged command creates the first key only inside the independent service.
$result=& $broker ENROLL
if ($LASTEXITCODE -ne 0){throw 'Unable to enroll the independent service. Preserve any existing keys.'}
$draft=$result | ConvertFrom-Json
$public=Join-Path $data 'state\reviewers.draft.json'
Confirm-PlainPath $public
if ($draft.status -ne 'PUBLIC_DRAFT' -or (Get-FileHash -LiteralPath $public).Hash -ne $draft.policy_sha256) {throw 'Public policy draft mismatch'}
[IO.File]::Copy($public,$policy,$false)
Confirm-SameFile $public $policy
if ((Get-FileHash -LiteralPath $policy).Hash -ne $draft.policy_sha256) {throw 'Check enrolled public key'}
Write-Output "ENROLLED $($draft.fingerprint)"
Write-Output 'Run scripts/auto_blind.py doctor inside the intended Codex conversation.'
