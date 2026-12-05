"""Hosts the legacy RTDataLogger4.dll in-process through pythonnet/.NET Framework (SPEC 8.2).

pythonnet is imported lazily so this module imports on any platform; only Windows can load the DLL.
"""
from __future__ import annotations

from pathlib import Path

_resolvers = []  # keep AssemblyResolve delegates alive for the process lifetime


def load_logdata_type(folder):
    """Return the .NET type `Chevron.MetOcean.LogData` from `<folder>\\RTDataLogger4.dll`."""
    folder = Path(folder).absolute()
    dll, host_config = folder / "RTDataLogger4.dll", folder / "host.config"
    for path in (dll, host_config):
        if not path.is_file():
            raise FileNotFoundError(f"{path.name} missing in {folder}")
    try:
        import pythonnet
        pythonnet.load("netfx")
        import clr
    except Exception as exc:
        raise RuntimeError(f"pythonnet with .NET Framework (netfx) is unavailable: {exc}") from exc
    clr.AddReference("System.Configuration")
    from System import AppDomain, ResolveEventHandler
    from System.Net import SecurityProtocolType, ServicePointManager
    from System.Reflection import Assembly, AssemblyName

    # Must precede any System.Configuration use: the DLL reads ida:* appSettings from host.config.
    AppDomain.CurrentDomain.SetData("APP_CONFIG_FILE", str(host_config))

    def resolve(sender, args):
        # python.exe ignores assemblyBinding redirects (e.g. Newtonsoft.Json 6 -> 10).
        candidate = folder / f"{AssemblyName(args.Name).Name}.dll"
        return Assembly.LoadFrom(str(candidate)) if candidate.is_file() else None

    handler = ResolveEventHandler(resolve)
    _resolvers.append(handler)
    AppDomain.CurrentDomain.AssemblyResolve += handler
    ServicePointManager.SecurityProtocol = SecurityProtocolType.Tls12  # Key Vault rejects defaults
    return Assembly.LoadFrom(str(dll)).GetType("Chevron.MetOcean.LogData", True)


def create_instance(logdata_type):
    from System import Activator
    return Activator.CreateInstance(logdata_type)


def log_mode_value(logdata_type, mode: int):
    from System import Enum
    return Enum.ToObject(logdata_type.GetNestedType("enumLogMode"), int(mode))
