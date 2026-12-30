# Windows USB Drive Manager

A small Windows utility that keeps one configured disk assigned to a chosen drive letter. It identifies the disk by its friendly name, serial number, and unique ID, then checks the assignment every three seconds.

## What it does

- Finds only a disk matching all three configured identifiers.
- Assigns the requested drive letter to its single GPT Basic Data partition.
- If another Basic partition already uses that letter, moves it to the first available letter from `Z:` down to `E:`.
- Removes the requested letter from a Reserved partition when necessary; it does not delete partitions or format disks.
- Logs activity to `drive_manager.log` beside the script and prevents a second instance from running.

> **Important:** This program can change drive-letter assignments on other disks. Applications that use the previous letter may stop working until updated. Review the target drive letter and connected disks before running it. The utility does not format or delete data, but use it only if you understand these changes.

## Requirements

- Windows 10 or later
- Python 3.9 or later
- Windows PowerShell with the Storage module
- Administrator privileges to change partition drive letters

## Configure

Set these environment variables in the same PowerShell window used to start the program. Replace the example placeholders with the exact values reported for your disk; do not commit your real disk identifiers to a public repository.

```powershell
$env:USB_DRIVE_FRIENDLY_NAME = "Your disk friendly name"
$env:USB_DRIVE_SERIAL = "Your disk serial number"
$env:USB_DRIVE_UNIQUE_ID = "Your disk unique ID"
$env:USB_DRIVE_LETTER = "D"
```

To inspect disk identifiers, open PowerShell and run:

```powershell
Get-Disk | Select-Object FriendlyName, SerialNumber, UniqueId
```

## Run

Open PowerShell as Administrator, set the environment variables above, then run:

```powershell
python .\disk_manager.py
```

Press `Ctrl+C` to stop. The log file is created beside the script; it is excluded from version control.

## Privacy

The repository contains no device-specific identifiers. The program reads identifiers from environment variables and does not send them over the network. Keep the generated log file private if you share diagnostic output.
