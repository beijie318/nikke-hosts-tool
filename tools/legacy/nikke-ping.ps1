param([int]$TimeoutMs = 1200, [int]$Attempts = 2)

$ErrorActionPreference = 'SilentlyContinue'

$domains = @(
  'nikke-jp.com','nikke-kr.com','nikke-en.com',
  'cloud.nikke-kr.com','cos-dev.nikke-kr.com',
  'jp-lobby.nikke-kr.com','jp-match.nikke-kr.com',
  'kr-lobby.nikke-kr.com','kr-match.nikke-kr.com',
  'global-lobby.nikke-kr.com','global-match.nikke-kr.com',
  'sea-lobby.nikke-kr.com','sea-match.nikke-kr.com',
  'hmt-lobby.nikke-kr.com','hmt-match.nikke-kr.com',
  'us-lobby.nikke-kr.com','us-match.nikke-kr.com'
)

function Get-DohIps($name) {
  $out = @()
  $urls = @(
    "https://1.1.1.1/dns-query?name=$name&type=A",
    "https://dns.google/resolve?name=$name&type=A",
    "https://dns.alidns.com/resolve?name=$name&type=1"
  )
  foreach ($u in $urls) {
    try {
      $r = Invoke-RestMethod -Uri $u -Headers @{ Accept = 'application/dns-json' } -TimeoutSec 4
      foreach ($a in $r.Answer) {
        if ($a.type -eq 1 -and $a.data -match '^\d{1,3}(\.\d{1,3}){3}$') { $out += $a.data }
      }
    } catch { }
  }
  $out
}

function Test-Tcp($ip, $ms) {
  $c = $null
  $sw = [Diagnostics.Stopwatch]::StartNew()
  try {
    $c = New-Object System.Net.Sockets.TcpClient
    $t = $c.ConnectAsync($ip, 443)
    if ($t.Wait($ms) -and $c.Connected) { $sw.Stop(); return [int]$sw.ElapsedMilliseconds }
    return -1
  } catch { return -1 }
  finally { if ($c) { $c.Close() } }
}

function Test-Tls($ip, $sni, $ms) {
  $c = $null
  $ssl = $null
  try {
    $c = New-Object System.Net.Sockets.TcpClient
    $t = $c.ConnectAsync($ip, 443)
    if (-not $t.Wait($ms)) { return $null }
    $cb = [System.Net.Security.RemoteCertificateValidationCallback] { param($s, $cert, $chain, $err) return $true }
    $ssl = New-Object System.Net.Security.SslStream($c.GetStream(), $false, $cb)
    $ssl.AuthenticateAsClient($sni)
    $subj = $ssl.RemoteCertificate.Subject
    return $subj
  } catch { return $null }
  finally { if ($ssl) { $ssl.Close() }; if ($c) { $c.Close() } }
}

function Cert-Match($subj, $domain) {
  if (-not $subj) { return $false }
  if ($subj -match [regex]::Escape("CN=" + $domain)) { return $true }
  $parts = $domain.Split('.')
  $wild = "*." + (($parts[1..($parts.Length - 1)]) -join '.')
  if ($subj -match [regex]::Escape("CN=" + $wild)) { return $true }
  return $false
}

$rows = @()
foreach ($d in $domains) {
  $ips = @()
  $ips += (Resolve-DnsName $d -Type A -ErrorAction SilentlyContinue | Where-Object { $_.IPAddress } | ForEach-Object { $_.IPAddress })
  $ips += Get-DohIps $d
  $ips = @($ips | Where-Object { $_ } | Select-Object -Unique)
  Write-Host ("[{0}] candidates: {1}" -f $d, ($ips -join ' '))
  foreach ($ip in $ips) {
    $best = [int]::MaxValue
    for ($i = 0; $i -lt $Attempts; $i++) {
      $r = Test-Tcp $ip $TimeoutMs
      if ($r -ge 0 -and $r -lt $best) { $best = $r }
    }
    if ($best -eq [int]::MaxValue) {
      $rows += [pscustomobject]@{ Domain = $d; IP = $ip; Ms = $null; Status = 'fail'; Tls = '' }
    } else {
      $rows += [pscustomobject]@{ Domain = $d; IP = $ip; Ms = $best; Status = 'ok'; Tls = '' }
    }
  }
}

Write-Host "`n=== 验证每个域名延迟最低的 3 个 IP 的证书 ==="
foreach ($d in $domains) {
  $top = $rows | Where-Object { $_.Domain -eq $d -and $_.Status -eq 'ok' } | Sort-Object Ms | Select-Object -First 3
  foreach ($r in $top) {
    $subj = Test-Tls $r.IP $d 2500
    $m = Cert-Match $subj $d
    $r.Tls = if ($subj) { ($(if ($m) { 'match' } else { 'MISMATCH' })) } else { 'no-tls' }
    Write-Host ("  {0,-26} {1,-16} {2,5}ms  {3}  {4}" -f $d, $r.IP, $r.Ms, $r.Tls, $subj)
  }
}

$rows | Sort-Object Domain, Ms | Export-Csv -NoTypeInformation -Encoding UTF8 -Path (Join-Path $PSScriptRoot 'nikke-ping.csv')

Write-Host "`n=== 每域名最优 ==="
$picks = @()
foreach ($d in $domains) {
  $best = $rows | Where-Object { $_.Domain -eq $d -and $_.Status -eq 'ok' -and ($_.Tls -ne 'MISMATCH') } | Sort-Object Ms | Select-Object -First 1
  if (-not $best) { $best = $rows | Where-Object { $_.Domain -eq $d -and $_.Status -eq 'ok' } | Sort-Object Ms | Select-Object -First 1 }
  if ($best) {
    $picks += [pscustomobject]@{ Domain = $d; IP = $best.IP; Ms = $best.Ms; Tls = $best.Tls }
    Write-Host ("  {0,-26} {1,-16} {2,5}ms  {3}" -f $best.Domain, $best.IP, $best.Ms, $best.Tls)
  } else {
    Write-Host ("  {0,-26} NO USABLE IP" -f $d)
  }
}
$picks | Export-Csv -NoTypeInformation -Encoding UTF8 -Path (Join-Path $PSScriptRoot 'nikke-picks.csv')
Write-Host "`nDONE"
