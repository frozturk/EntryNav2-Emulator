# Lend this PC's Bluetooth to the emulator, or take it back: lend.ps1 lend | back
# Only one of them can use it: while it is lent, Windows has no Bluetooth (headphones, mouse...).
# Once per PC, as administrator: winget install usbipd, then: usbipd bind --busid X (X: see "usbipd list")
param([Parameter(Mandatory)][ValidateSet('lend', 'back')][string]$What)
$usbipd = 'C:\Program Files\usbipd-win\usbipd.exe'; $distro = 'EntryNav2-Build'
if (-not (Test-Path $usbipd)) { Write-Host 'usbipd is missing: winget install usbipd'; exit 1 }
$device = (& $usbipd state | ConvertFrom-Json).Devices | Where-Object { $_.BusId -and $_.Description -match 'Bluetooth' } | Select-Object -First 1
if (-not $device) { Write-Host 'This PC has no Bluetooth adapter that can be lent.'; exit 1 }

function Set-Radio([string]$State) {
    Add-Type -AssemblyName System.Runtime.WindowsRuntime
    $wait = [System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' } | Select-Object -First 1
    function Wait-For($Operation, [type]$Type) { $task = $wait.MakeGenericMethod($Type).Invoke($null, @($Operation)); [void]$task.Wait(10000); $task.Result }
    [void][Windows.Devices.Radios.Radio, Windows.System.Devices, ContentType = WindowsRuntime]
    [void](Wait-For ([Windows.Devices.Radios.Radio]::RequestAccessAsync()) ([Windows.Devices.Radios.RadioAccessStatus]))
    foreach ($try in 1..20) { # after it comes back, Windows needs a few seconds to find it
        $radio = Wait-For ([Windows.Devices.Radios.Radio]::GetRadiosAsync()) ([System.Collections.Generic.IReadOnlyList[Windows.Devices.Radios.Radio]]) | Where-Object { $_.Kind -eq 'Bluetooth' } | Select-Object -First 1
        if ($radio) { break }
        Start-Sleep -Milliseconds 500
    }
    if (-not $radio) { return "$State failed: Windows doesn't see it" }
    if ("$($radio.State)" -ne $State) { [void](Wait-For ($radio.SetStateAsync($State)) ([Windows.Devices.Radios.RadioAccessStatus])) }
    "$($radio.State)"
}

if ($What -eq 'lend') {
    if (-not $device.PersistedGuid) { Write-Host "Once, as administrator: usbipd bind --busid $($device.BusId)"; exit 1 }
    if (-not $device.ClientIPAddress) {
        Write-Host "Windows Bluetooth: $(Set-Radio Off)"
        & $usbipd attach --wsl $distro --busid $device.BusId
        if ($LASTEXITCODE) { Write-Host "Windows Bluetooth: $(Set-Radio On)"; exit 1 }
    }
    & wsl.exe -d $distro -u root --exec sh -c 'modprobe btusb; for i in $(seq 20); do [ -e /sys/class/bluetooth/hci0 ] && exit 0; sleep 0.5; done; exit 1'
    if ($LASTEXITCODE) { Write-Host 'The adapter did not appear in WSL.'; exit 1 }
    Write-Host 'Bluetooth is lent to iDrive.'
} else {
    if ($device.ClientIPAddress) { & $usbipd detach --busid $device.BusId; Start-Sleep 2 }
    Write-Host "Windows Bluetooth: $(Set-Radio On)"
}
