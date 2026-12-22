"""Run the local operator dashboard with ``python -m src.api``."""

from __future__ import annotations

import os
import ipaddress
import logging
from pathlib import Path

import uvicorn
from src.api import lan_security


def _claim_local_database():
    """Keep a second Windows launcher from recovering the live worker's open session."""
    if os.name != "nt":
        return None
    import ctypes
    from hashlib import sha256
    from src.api.app import INSPECTION_DATABASE_PATH

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_wchar_p]
    kernel.CreateMutexW.restype = ctypes.c_void_p
    identity = sha256(os.path.normcase(str(INSPECTION_DATABASE_PATH)).encode()).hexdigest()
    ctypes.set_last_error(0)
    handle = kernel.CreateMutexW(None, False, "Local\\TambanInspection-" + identity)
    if not handle:
        raise ctypes.WinError(ctypes.get_last_error())
    if ctypes.get_last_error() == 183:  # ERROR_ALREADY_EXISTS
        kernel.CloseHandle(ctypes.c_void_p(handle))
        raise SystemExit("A dashboard already owns this inspection database. Reconnect to the existing backend.")
    # The process owns this handle through Uvicorn shutdown. Windows releases
    # it automatically on normal exit or a crash.
    return handle


def main() -> None:
    host = os.getenv("LEMURU_HOST", "127.0.0.1")
    try:
        loopback = ipaddress.ip_address(host).is_loopback
    except ValueError:
        loopback = host.lower() == "localhost"
    certfile = os.getenv("LEMURU_TLS_CERTFILE")
    keyfile = os.getenv("LEMURU_TLS_KEYFILE")
    if not loopback:
        logging.warning("Binding the dashboard beyond localhost exposes it to the network; secure LAN authentication and HTTPS are required.")
        if not lan_security.enabled():
            raise SystemExit("Set FISH_LAN_AUTH=1 and configure role tokens before binding beyond localhost.")
        if not certfile or not keyfile:
            raise SystemExit("Set LEMURU_TLS_CERTFILE and LEMURU_TLS_KEYFILE before binding beyond localhost.")
    if lan_security.enabled():
        try:
            lan_security.configured_tokens()
        except ValueError as exc:
            raise SystemExit(str(exc)) from exc
    if bool(certfile) != bool(keyfile) or (certfile and (not Path(certfile).is_file() or not Path(keyfile).is_file())):
        raise SystemExit("Both TLS certificate and key must be existing files.")
    owner = _claim_local_database()
    try:
        uvicorn.run(
            "src.api.app:app",
            host=host,
            port=int(os.getenv("LEMURU_PORT", "8000")),
            reload=False,
            ssl_certfile=certfile,
            ssl_keyfile=keyfile,
        )
    finally:
        if owner is not None:
            import ctypes
            ctypes.windll.kernel32.CloseHandle(ctypes.c_void_p(owner))


if __name__ == "__main__":
    main()

