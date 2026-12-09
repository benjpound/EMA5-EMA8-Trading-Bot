# Saves your Alpaca PAPER keys on this PC (your Windows user only), so start-crypto-bot.bat can use them.
# The keys stay on this computer. Never paste them into a chat.
Write-Host "Alpaca PAPER keys: log in at https://app.alpaca.markets, switch to your Paper account, then API Keys > Generate."
Write-Host "What you type here is hidden."
$k = Read-Host "API Key ID (paper keys start with PK)" -AsSecureString
$s = Read-Host "Secret Key" -AsSecureString
$plain = { param($x) [Runtime.InteropServices.Marshal]::PtrToStringAuto([Runtime.InteropServices.Marshal]::SecureStringToBSTR($x)) }
$kid = (& $plain $k).Trim()
$sec = (& $plain $s).Trim()
if (-not $kid -or -not $sec) { Write-Host "Nothing saved: both keys are needed."; exit 1 }
if (-not $kid.StartsWith("PK")) {
  Write-Host "That key ID does not start with PK, so it looks like a LIVE (real money) key. Nothing saved."
  Write-Host "Generate keys on the Paper account instead."
  exit 1
}
[Environment]::SetEnvironmentVariable("ALPACA_KEY", $kid, "User")
[Environment]::SetEnvironmentVariable("ALPACA_SECRET", $sec, "User")
Write-Host "Saved for your Windows user. Now double-click start-crypto-bot.bat."
Write-Host "To remove them later: [Environment]::SetEnvironmentVariable('ALPACA_KEY', `$null, 'User') and the same for ALPACA_SECRET."
