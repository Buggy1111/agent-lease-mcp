# Spustí WSL a všechny běžné služby po přihlášení do Windows.
# Před ručním spuštěním a případným naplánováním viz README.md v tomto adresáři.
# systemd služby samy WSL instanci naživu neudrží (Microsoft to výslovně uvádí),
# proto tenhle skript drží WSL běžící spuštěným procesem.
param(
    [ValidateNotNullOrEmpty()][string]$Distro = "Ubuntu",
    [ValidatePattern('^[a-zA-Z0-9][a-zA-Z0-9._-]{0,63}$')]
    [string[]]$Agents = @("codex", "claude-code")
)
$ErrorActionPreference = "Stop"

function Invoke-WslChecked {
    param([string[]]$WslArguments)
    & wsl -d $Distro -- @WslArguments
    if ($LASTEXITCODE -ne 0) {
        throw ("WSL '{0}' returned exit code {1}: {2}" -f $Distro, $LASTEXITCODE, ($WslArguments -join ' '))
    }
}

$services = @("agent-lease-broker.service")
foreach ($a in $Agents) { $services += "agent-lease-bridge@$a.service" }
$services += @("agent-lease-codex-wake.service", "agent-lease-web.service")
Invoke-WslChecked -WslArguments (@("systemctl", "--user", "start") + $services)
foreach ($service in $services) {
    # is-active for several units succeeds if ANY is active; check each separately.
    Invoke-WslChecked -WslArguments @("systemctl", "--user", "is-active", "--quiet", $service)
}
# držák: bez běžícího procesu WSL po chvíli usne
Invoke-WslChecked -WslArguments @("sleep", "infinity")
