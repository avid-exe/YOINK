param([Parameter(Mandatory)][string]$SshLogin,[long]$ReleaseRun)
$ErrorActionPreference='Stop'
$PSNativeCommandUseErrorActionPreference=$true
if ($SshLogin -notmatch '^ibssh_[a-z0-9]+@ssh\.instabox\.sh$') {throw 'Expected an InstaBox SSH login'}
$revision=(git rev-parse HEAD).Trim()
if ($revision -notmatch '^[a-f0-9]{40}$') {throw 'Invalid revision'}
$package=Join-Path $env:TEMP "yoink-$revision.tar"
if ($ReleaseRun) {
  $run=gh run view $ReleaseRun -R avid-exe/YOINK --json headSha,headBranch,conclusion,workflowName | ConvertFrom-Json
  if ($run.conclusion -ne 'success' -or $run.headSha -ne $revision -or $run.headBranch -ne 'main' -or $run.workflowName -ne 'Prepare SSH release') {throw 'Release validation failed'}
  $stage=New-Item -ItemType Directory -Path (Join-Path $env:TEMP ([Guid]::NewGuid().ToString()))
  gh run download $ReleaseRun -R avid-exe/YOINK -n "yoink-$revision" -D $stage.FullName
  $package=Join-Path $stage.FullName "yoink-$revision.tar"
  $expected=(Get-Content (Join-Path $stage.FullName 'SHA256SUMS') -Raw).Split(' ')[0]
  if ((Get-FileHash $package).Hash -ne $expected) {throw 'Invalid archive digest'}
} else {
  git archive --output=$package HEAD
}
scp -q -P 2222 $package "${SshLogin}:/data/tmp/yoink-$revision.tar"
ssh -p 2222 $SshLogin "grep -Fxq m_agrh35ote375ygijyz3bewbxhq /etc/instabox/identity && sudo mkdir -p /data/yoink/releases/$revision && sudo tar --no-same-owner -xf /data/tmp/yoink-$revision.tar -C /data/yoink/releases/$revision && sudo bash /data/yoink/releases/$revision/ops/install.sh $revision"

