#Requires -Version 5.1
<#
.SYNOPSIS
Create or update the current user's Stoner Image Start menu shortcut.
.DESCRIPTION
Use CONDA_EXE to find the stoner_image environment and the installed icon.
Run the installer again after moving the checkout or Conda environment.
.PARAMETER StartMenuDirectory
Shortcut destination. Defaults to the current user's Start menu Programs folder.
#>
[CmdletBinding(SupportsShouldProcess)]
param(
    [string]$StartMenuDirectory = [Environment]::GetFolderPath('Programs')
)

$ErrorActionPreference = 'Stop'
if ([Environment]::OSVersion.Platform -ne [PlatformID]::Win32NT) {
    throw 'This script requires Windows.'
}
if (-not $env:CONDA_EXE -or -not (Test-Path -LiteralPath $env:CONDA_EXE -PathType Leaf)) {
    throw 'Set CONDA_EXE to the full path of your conda executable before running this script.'
}
$condaExe = (Resolve-Path -LiteralPath $env:CONDA_EXE).ProviderPath
$repoRoot = Split-Path $PSScriptRoot -Parent

$environmentJson = & $condaExe env list --json
if ($LASTEXITCODE -ne 0) { throw 'Could not list conda environments.' }
$environments = $environmentJson | ConvertFrom-Json
$prefixes = @($environments.envs | Where-Object {
    (Split-Path $_ -Leaf) -eq 'stoner_image'
} | Sort-Object -Unique)
if ($prefixes.Count -ne 1) {
    throw 'Expected exactly one conda environment named stoner_image.'
}
$prefix = $prefixes[0]
$pythonExe = Join-Path $prefix 'python.exe'
if (-not (Test-Path -LiteralPath $pythonExe -PathType Leaf)) {
    throw "The environment's Python executable does not exist: $pythonExe"
}

$iconQuery = 'import json; from stoner_image import APP_ICON, APP_USER_MODEL_ID; ' +
    'print(json.dumps(dict(icon=str(APP_ICON), app_id=APP_USER_MODEL_ID)))'
$identityJson = & $pythonExe -c $iconQuery
if ($LASTEXITCODE -ne 0) { throw 'Install Stoner Image in the stoner_image environment first.' }
$identity = $identityJson | ConvertFrom-Json
$iconPath = $identity.icon
$appId = $identity.app_id
if (-not (Test-Path -LiteralPath $iconPath -PathType Leaf) -or -not $appId) {
    throw 'The installed Stoner Image package is missing its application icon or Windows identity.'
}
if ([string]::IsNullOrWhiteSpace($StartMenuDirectory)) {
    throw 'Could not determine the Start menu Programs directory.'
}
$shortcutDirectory = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($StartMenuDirectory)
$shortcutPath = Join-Path $shortcutDirectory 'Stoner Image.lnk'
if (-not $PSCmdlet.ShouldProcess($shortcutPath, 'Create or update Start menu shortcut')) { return }

# WScript creates the link. IPropertyStore writes the identity used by the taskbar.
if (-not ('StonerImageShortcut' -as [type])) {
    Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
using System.Runtime.InteropServices.ComTypes;

public static class StonerImageShortcut
{
    [StructLayout(LayoutKind.Sequential, Pack = 4)]
    private struct PropertyKey
    {
        public Guid FormatId;
        public uint PropertyId;
    }

    [StructLayout(LayoutKind.Sequential)]
    private struct PropVariant
    {
        public ushort Type;
        private ushort reserved1, reserved2, reserved3;
        public IntPtr String;
        private IntPtr unionPadding;
    }

    [ComImport, Guid("886D8EEB-8CF2-4446-8D02-CDBA1DBDCF99"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    private interface IPropertyStore
    {
        void GetCount(out uint count);
        void GetAt(uint index, out PropertyKey key);
        void GetValue(ref PropertyKey key, out PropVariant value);
        void SetValue(ref PropertyKey key, ref PropVariant value);
        void Commit();
    }

    public static void SetAppId(string path, string appId)
    {
        var shellLinkType = Type.GetTypeFromCLSID(new Guid("00021401-0000-0000-C000-000000000046"));
        var shellLink = Activator.CreateInstance(shellLinkType);
        var value = new PropVariant { Type = 31, String = Marshal.StringToCoTaskMemUni(appId) };
        try
        {
            var file = (IPersistFile)shellLink;
            file.Load(path, 2); // STGM_READWRITE
            var properties = (IPropertyStore)shellLink;
            var key = new PropertyKey { FormatId = new Guid("9F4C2855-9F79-4B39-A8D0-E1D42DE1D5F3"), PropertyId = 5 };
            properties.SetValue(ref key, ref value);
            properties.Commit();
            file.Save(path, true);
        }
        finally
        {
            Marshal.FreeCoTaskMem(value.String);
            Marshal.FinalReleaseComObject(shellLink);
        }
    }
}
'@
}

[IO.Directory]::CreateDirectory($shortcutDirectory) | Out-Null
$temporaryPath = Join-Path $shortcutDirectory ([Guid]::NewGuid().ToString() + '.lnk')
try {
    $shell = New-Object -ComObject WScript.Shell
    $shortcut = $shell.CreateShortcut($temporaryPath)
    $shortcut.TargetPath = $condaExe
    $shortcut.Arguments = 'run --no-capture-output --prefix "{0}" "{1}" -m stoner_image' -f $prefix, $pythonExe
    $shortcut.WorkingDirectory = $repoRoot
    $shortcut.Description = 'Run Stoner Image in its conda environment'
    $shortcut.IconLocation = "$iconPath,0"
    $shortcut.WindowStyle = 7 # Keep the Conda console minimised for diagnostics.
    $shortcut.Save()
    [StonerImageShortcut]::SetAppId($temporaryPath, $appId)
    Move-Item -LiteralPath $temporaryPath -Destination $shortcutPath -Force
}
finally {
    if (Test-Path -LiteralPath $temporaryPath) { Remove-Item -LiteralPath $temporaryPath }
}
Write-Output "Created Start menu shortcut: $shortcutPath"
