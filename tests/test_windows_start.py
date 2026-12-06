"""Exercise the starter in real PowerShell; every WSL call is replaced by a function."""

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

STARTER = Path(__file__).resolve().parents[1] / 'deploy/windows/start-bridge.ps1'
POWERSHELL = shutil.which('pwsh') or shutil.which('powershell.exe')
pytestmark = pytest.mark.skipif(not POWERSHELL, reason='PowerShell is not installed')


def ps_literal(value):
    return "'" + value.replace("'", "''") + "'"


def run_starter(*, agents=None, fail='', distro='TEST-ONLY-NOT-A-REAL-DISTRO'):
    path = str(STARTER)
    if os.name != 'nt' and Path(POWERSHELL).name.lower().endswith('.exe'):
        path = subprocess.run(['wslpath', '-w', path], check=True, capture_output=True, text=True).stdout.strip()
    extra = '' if agents is None else ' -Agents @(' + ','.join(ps_literal(a) for a in agents) + ')'
    command = f'''
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)
$global:StarterCalls = New-Object 'System.Collections.Generic.List[object]'
$global:StarterFailure = {ps_literal(fail)}
function global:wsl {{
    $global:StarterCalls.Add(@($args))
    $global:LASTEXITCODE = 0
    if (($global:StarterFailure -eq 'start' -and $args -contains 'start') -or
        ($global:StarterFailure -eq 'health' -and $args -contains 'is-active' -and $args -contains 'agent-lease-web.service') -or
        ($global:StarterFailure -eq 'holder' -and $args -contains 'sleep')) {{
        $global:LASTEXITCODE = 42
    }}
}}
if ((Get-Command wsl).CommandType -ne 'Function') {{ throw 'Mock WSL not installed' }}
$failed = $false
$message = ''
$errorType = ''
try {{ & {ps_literal(path)} -Distro {ps_literal(distro)}{extra} }}
catch {{ $failed = $true; $message = $_.Exception.Message; $errorType = $_.Exception.GetType().FullName }}
@{{calls=@($global:StarterCalls.ToArray()); failed=$failed; message=$message; error_type=$errorType}} | ConvertTo-Json -Depth 8 -Compress
'''
    run = subprocess.run([POWERSHELL, '-NoLogo', '-NoProfile', '-NonInteractive', '-Command', command],
                         check=False, capture_output=True, text=True, timeout=30)
    assert run.returncode == 0, run.stderr
    result = json.loads(run.stdout.strip().lstrip('\ufeff'))
    if result['error_type'] == 'System.Management.Automation.PSSecurityException':
        pytest.skip('Host execution policy blocks this script location; no policy bypass is used')
    return result


def started_services(result):
    return [service for call in result['calls'] if 'start' in call for service in call[call.index('start') + 1:]]


def test_default_starts_and_checks_all_five_services():
    result = run_starter()
    services = ['agent-lease-broker.service', 'agent-lease-bridge@codex.service',
                'agent-lease-bridge@claude-code.service', 'agent-lease-codex-wake.service', 'agent-lease-web.service']
    assert not result['failed'], result['message']
    assert started_services(result) == services
    checks = [call[-1] for call in result['calls'] if 'is-active' in call]
    assert checks == services
    assert result['calls'][-1][-2:] == ['sleep', 'infinity']
    assert all(call[0:2] == ['-d', 'TEST-ONLY-NOT-A-REAL-DISTRO'] for call in result['calls'])


def test_custom_agents_and_distribution_are_preserved():
    result = run_starter(agents=['worker-a', 'codex'], distro='TEST ONLY distribution')
    assert not result['failed'], result['message']
    assert started_services(result) == ['agent-lease-broker.service', 'agent-lease-bridge@worker-a.service',
                                        'agent-lease-bridge@codex.service', 'agent-lease-codex-wake.service', 'agent-lease-web.service']
    assert all(call[1] == 'TEST ONLY distribution' for call in result['calls'])


@pytest.mark.parametrize('failure', ['start', 'health', 'holder'])
def test_native_failure_is_reported_and_never_ignored(failure):
    result = run_starter(fail=failure)
    assert result['failed'], result
    assert '42' in result['message']
    if failure != 'holder':
        assert not any('sleep' in call for call in result['calls'])
    if failure == 'start':
        assert len(result['calls']) == 1
    if failure == 'health':
        assert result['calls'][-1][-1] == 'agent-lease-web.service'


def test_invalid_agent_is_rejected_before_wsl():
    result = run_starter(agents=['bad/agent'])
    assert result['failed']
    assert result['calls'] == []


def test_starter_parses_without_execution_or_external_registration():
    path = str(STARTER)
    if os.name != 'nt' and Path(POWERSHELL).name.lower().endswith('.exe'):
        path = subprocess.run(['wslpath', '-w', path], check=True, capture_output=True, text=True).stdout.strip()
    command = f'''
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)
$tokens = $null
$parseErrors = $null
$ast = [System.Management.Automation.Language.Parser]::ParseFile({ps_literal(path)}, [ref]$tokens, [ref]$parseErrors)
$agentParameter = $ast.ParamBlock.Parameters | Where-Object {{ $_.Name.VariablePath.UserPath -eq 'Agents' }}
$commands = @($ast.FindAll({{param($node) $node -is [System.Management.Automation.Language.CommandAst]}}, $true) | ForEach-Object {{ $_.GetCommandName() }})
@{{errors=@($parseErrors | ForEach-Object {{ $_.Message }}); commands=$commands; default_agents=@($agentParameter.DefaultValue.SafeGetValue())}} | ConvertTo-Json -Depth 6 -Compress
'''
    run = subprocess.run([POWERSHELL, '-NoLogo', '-NoProfile', '-NonInteractive', '-Command', command],
                         check=False, capture_output=True, text=True, timeout=30)
    assert run.returncode == 0, run.stderr
    result = json.loads(run.stdout.strip().lstrip('\ufeff'))
    assert result['errors'] == []
    assert result['default_agents'] == ['codex', 'claude-code']
    assert 'wsl' in result['commands']
    assert set(result['commands']) <= {'wsl', 'Invoke-WslChecked'}


def test_stop_preference_does_not_replace_native_exit_code_check():
    command = '''
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)
$nativeHost = (Get-Process -Id $PID).Path
& $nativeHost -NoLogo -NoProfile -NonInteractive -Command 'exit 42'
@{reached_after_native=$true; native_exit=$LASTEXITCODE} | ConvertTo-Json -Compress
'''
    run = subprocess.run([POWERSHELL, '-NoLogo', '-NoProfile', '-NonInteractive', '-Command', command],
                         check=False, capture_output=True, text=True, timeout=30)
    assert run.returncode == 0, run.stderr
    result = json.loads(run.stdout.strip().lstrip('\ufeff'))
    assert result == {'reached_after_native': True, 'native_exit': 42}
