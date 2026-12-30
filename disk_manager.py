import ctypes
import logging
import os
import re
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path


CHECK_INTERVAL_SECONDS = 3
LOG_FILE = Path(__file__).resolve().parent / "drive_manager.log"
ERROR_ALREADY_EXISTS = 183

logging.basicConfig(
    filename=str(LOG_FILE),
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
    encoding="utf-8",
)


@dataclass(frozen=True)
class Configuration:
    friendly_name: str
    serial_number: str
    unique_id: str
    drive_letter: str


def load_configuration():
    values = {
        "friendly_name": os.environ.get("USB_DRIVE_FRIENDLY_NAME", "").strip(),
        "serial_number": os.environ.get("USB_DRIVE_SERIAL", "").strip(),
        "unique_id": os.environ.get("USB_DRIVE_UNIQUE_ID", "").strip(),
        "drive_letter": os.environ.get("USB_DRIVE_LETTER", "D").strip().upper(),
    }

    missing = [
        name
        for name, value in (
            ("USB_DRIVE_FRIENDLY_NAME", values["friendly_name"]),
            ("USB_DRIVE_SERIAL", values["serial_number"]),
            ("USB_DRIVE_UNIQUE_ID", values["unique_id"]),
        )
        if not value
    ]
    if missing:
        raise ValueError(
            "Set the required environment variables before starting: "
            + ", ".join(missing)
        )

    if not re.fullmatch(r"[A-Z]", values["drive_letter"], flags=re.ASCII):
        raise ValueError("USB_DRIVE_LETTER must be a single letter from A to Z.")

    return Configuration(**values)


POWERSHELL_SCRIPT = r"""
$ErrorActionPreference = 'Stop'

try {
    $targetFriendlyName = $env:USB_DRIVE_FRIENDLY_NAME
    $targetSerial = $env:USB_DRIVE_SERIAL
    $targetUniqueId = $env:USB_DRIVE_UNIQUE_ID
    $targetDrive = $env:USB_DRIVE_LETTER

    $matches = @(
        Get-Disk | Where-Object {
            ([string]$_.FriendlyName).Trim() -eq $targetFriendlyName -and
            ([string]$_.SerialNumber).Trim() -eq $targetSerial -and
            ([string]$_.UniqueId).Trim() -eq $targetUniqueId
        }
    )

    if ($matches.Count -eq 0) {
        Write-Output 'Target disk not connected.'
        exit 0
    }

    if ($matches.Count -gt 1) {
        throw 'More than one disk matches the target identifiers. No changes made.'
    }

    $targetDisk = $matches[0]
    $basicGuid = 'ebd0a0a2-b9e5-4433-87c0-68b6b72699c7'

    $targetPartitions = @(
        Get-Partition -DiskNumber $targetDisk.Number |
        Where-Object {
            $_.Type -eq 'Basic' -and
            ([string]$_.GptType).Trim('{}').ToLower() -eq $basicGuid
        }
    )

    if ($targetPartitions.Count -ne 1) {
        throw 'Expected exactly one Basic Data partition on target disk. No changes made.'
    }

    $targetPartition = $targetPartitions[0]
    $dOwners = @(Get-Partition -DriveLetter $targetDrive -ErrorAction SilentlyContinue)

    foreach ($owner in $dOwners) {
        $isTarget =
            ($owner.DiskNumber -eq $targetPartition.DiskNumber) -and
            ($owner.PartitionNumber -eq $targetPartition.PartitionNumber)

        if ($isTarget) {
            continue
        }

        if ($owner.Type -eq 'Reserved') {
            Remove-PartitionAccessPath `
                -DiskNumber $owner.DiskNumber `
                -PartitionNumber $owner.PartitionNumber `
                -AccessPath "$($targetDrive):\"

            Write-Output "Removed $($targetDrive): from Reserved partition on Disk $($owner.DiskNumber)."
            continue
        }

        if ($owner.Type -eq 'Basic') {
            $usedLetters = @(
                Get-PSDrive -PSProvider FileSystem |
                ForEach-Object { $_.Name.ToUpper() }
            )

            $usedLetters += @(
                Get-Partition |
                Where-Object { $_.DriveLetter } |
                ForEach-Object { $_.DriveLetter.ToString().ToUpper() }
            )

            $freeLetter = $null
            foreach ($letter in @(
                'Z','Y','X','W','V','U','T','S','R',
                'Q','P','O','N','M','L','K','J','I',
                'H','G','F','E'
            )) {
                if ($letter -notin $usedLetters) {
                    $freeLetter = $letter
                    break
                }
            }

            if (-not $freeLetter) {
                throw 'No free drive letter available to move the other partition.'
            }

            Set-Partition `
                -DiskNumber $owner.DiskNumber `
                -PartitionNumber $owner.PartitionNumber `
                -NewDriveLetter $freeLetter

            Write-Output "Moved another partition from $($targetDrive): to $freeLetter`:"
            continue
        }

        throw "$($targetDrive): belongs to a non-Basic, non-Reserved partition. No automatic change made."
    }

    $targetPartition = Get-Partition `
        -DiskNumber $targetDisk.Number `
        -PartitionNumber $targetPartition.PartitionNumber

    if ($targetPartition.DriveLetter -ne $targetDrive) {
        Set-Partition `
            -DiskNumber $targetDisk.Number `
            -PartitionNumber $targetPartition.PartitionNumber `
            -NewDriveLetter $targetDrive

        Write-Output "Assigned $($targetDrive): to the target disk."
    }

    exit 0
}
catch {
    Write-Error $_
    exit 1
}
"""


def create_single_instance_mutex():
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    create_mutex = kernel32.CreateMutexW
    create_mutex.argtypes = (ctypes.c_void_p, ctypes.c_bool, ctypes.c_wchar_p)
    create_mutex.restype = ctypes.c_void_p

    ctypes.set_last_error(0)
    mutex = create_mutex(None, False, "Global\\USB_Drive_Manager")
    error_code = ctypes.get_last_error()
    if not mutex:
        raise ctypes.WinError(error_code)
    if error_code == ERROR_ALREADY_EXISTS:
        logging.warning("Another instance is already running. Exiting.")
        raise SystemExit(0)

    return mutex


def check_drive(configuration):
    environment = os.environ.copy()
    environment.update(
        {
            "USB_DRIVE_FRIENDLY_NAME": configuration.friendly_name,
            "USB_DRIVE_SERIAL": configuration.serial_number,
            "USB_DRIVE_UNIQUE_ID": configuration.unique_id,
            "USB_DRIVE_LETTER": configuration.drive_letter,
        }
    )

    result = subprocess.run(
        [
            "powershell.exe",
            "-NoProfile",
            "-NonInteractive",
            "-Command",
            POWERSHELL_SCRIPT,
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=30,
        creationflags=subprocess.CREATE_NO_WINDOW,
        env=environment,
        check=False,
    )

    output = (result.stdout or "").strip()
    error = (result.stderr or "").strip()
    if result.returncode != 0:
        raise RuntimeError(error or output or "PowerShell returned an error.")

    if output and output != "Target disk not connected.":
        logging.info(output)

    return output


def main():
    configuration = load_configuration()
    mutex = create_single_instance_mutex()
    logging.info("USB Drive Manager started.")
    last_error = None

    try:
        while True:
            try:
                check_drive(configuration)
                last_error = None
            except Exception as exc:
                message = str(exc)
                if message != last_error:
                    logging.error(message)
                    last_error = message

            time.sleep(CHECK_INTERVAL_SECONDS)
    finally:
        close_handle = ctypes.WinDLL("kernel32", use_last_error=True).CloseHandle
        close_handle.argtypes = (ctypes.c_void_p,)
        close_handle.restype = ctypes.c_bool
        close_handle(mutex)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        logging.info("USB Drive Manager stopped manually.")
    except (OSError, ValueError) as exc:
        logging.error("%s", exc)
        raise SystemExit(str(exc)) from exc
