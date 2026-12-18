#!/usr/bin/python3 -I
"""Send Luciole's selection to an online Taildrop device."""

import errno
import html
import os
import re
import select
import subprocess
import sys
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from ipaddress import ip_address
from pathlib import Path
from typing import NamedTuple, TextIO


class Cancelled(Exception):
    pass


class Device(NamedTuple):
    name: str
    address: str

    @property
    def destination(self) -> str:
        return f"[{self.address}]:" if ":" in self.address else f"{self.address}:"


def online_devices(output: str) -> list[Device]:
    devices = []
    for row in output.splitlines():
        fields = row.split("\t")
        if len(fields) < 2 or "offline" in fields[2:]:
            continue
        address, name = fields[:2]
        devices.append(Device(name, str(ip_address(address))))
    return devices


def choose_device(count: int) -> Device:
    result = subprocess.run(
        ["tailscale", "file", "cp", "--targets"], capture_output=True, text=True
    )
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or "Could not list Taildrop devices.")
    devices = online_devices(result.stdout)
    if not devices:
        raise RuntimeError("No online Taildrop devices. Check your Tailscale connection.")

    prompt = f"Send {count} item{'s' if count != 1 else ''} to"
    choice = subprocess.run(
        [
            "rofi", "-dmenu", "-no-custom", "-no-auto-select", "-format", "i",
            "-p", prompt, "-i", "-lines", str(min(10, len(devices))),
        ],
        input="".join(f"{device.name}    {device.address}\n" for device in devices),
        capture_output=True,
        text=True,
    )
    if choice.returncode == 1:
        raise Cancelled
    if choice.returncode:
        raise RuntimeError(choice.stderr.strip() or "Could not open Rofi.")
    index = choice.stdout.strip()
    if not index.isdecimal() or int(index) >= len(devices):
        raise Cancelled
    return devices[int(index)]


def update(progress: TextIO, message: str) -> None:
    try:
        print(message, file=progress, flush=True)
    except BrokenPipeError:
        raise Cancelled from None


def monitor(master: int, progress: TextIO) -> str:
    # Zenity closing its end of the pipe cancels even a silent compression job.
    events = select.poll()
    events.register(progress, 0)
    events.register(master, select.POLLIN)
    output = b""
    while True:
        ready = dict(events.poll())
        if progress.fileno() in ready:
            raise Cancelled
        try:
            chunk = os.read(master, 4096)
        except OSError as error:
            if error.errno == errno.EIO:  # Linux signals PTY closure with EIO.
                break
            raise
        if not chunk:
            break
        output = (output + chunk)[-4096:]
        line = output.rsplit(b"\r", 1)[-1]
        match = re.search(rb"(\d{1,3})\.\d+%\s+ETA ", line)
        if match:
            # 100 closes Zenity, even if more files are queued.
            update(progress, str(min(99, int(match[1]))))
    message = output.decode(errors="replace").replace("\x1b[K", "").strip()
    return message.splitlines()[-1] if message else ""


def run_step(command: list, label: str, progress: TextIO) -> None:
    update(progress, "0\n# " + html.escape(" ".join(label.splitlines())))
    # Tailscale prints byte progress only when stderr is a terminal.
    master, slave = os.openpty()
    try:
        with os.fdopen(slave, "wb") as terminal:
            child = subprocess.Popen(command, stdin=subprocess.DEVNULL, stderr=terminal)
        with child:
            try:
                error = monitor(master, progress)
            except BaseException:
                child.terminate()
                raise
            if child.wait():
                raise RuntimeError(error or f"{label} failed")
    finally:
        os.close(master)


@contextmanager
def prepared_file(path: Path, prefix: str, progress: TextIO) -> Iterator[Path]:
    if not path.is_dir():
        yield path
        return
    with tempfile.TemporaryDirectory(dir="/tmp", prefix="taildrop-") as tmp:
        archive = Path(tmp) / (path.name + ".zip")
        run_step(
            ["bsdtar", "--format", "zip", "-cf", archive, "-C", path.parent, "--", "./" + path.name],
            f"{prefix}Compressing {path.name}",
            progress,
        )
        yield archive


def notify(title: str, body: str) -> None:
    try:
        subprocess.run(
            ["notify-send", "-a", "Taildrop", "-i", "document-send", "--", title, html.escape(body)],
            check=True,
        )
    except (OSError, subprocess.CalledProcessError):
        print(f"{title}: {body}", file=sys.stderr)


def send(paths: list[Path]) -> None:
    if not paths:
        raise RuntimeError("Select files or folders in Luciole first.")
    for path in paths:
        if path.is_symlink() or not (path.is_file() or path.is_dir()):
            raise RuntimeError(f"Select a regular file or folder instead of {path.name}.")
        if path.is_dir() and path.resolve() in (Path("/"), Path("/tmp")):
            raise RuntimeError("Select folders inside this directory instead.")

    count = len(paths)
    device = choose_device(count)
    sent = 0
    with subprocess.Popen(
        ["zenity", "--progress", "--auto-close", "--width=440", "--title=Taildrop",
         "--text=Preparing transfer…"],
        stdin=subprocess.PIPE,
        text=True,
    ) as dialog:
        try:
            for index, path in enumerate(paths, 1):
                prefix = f"{index}/{count}  ·  "
                with prepared_file(path, prefix, dialog.stdin) as source:
                    run_step(
                        ["tailscale", "file", "cp", source, device.destination],
                        f"{prefix}Sending {source.name} to {device.name}",
                        dialog.stdin,
                    )
                    sent += 1
        except Cancelled:
            notify("Transfer cancelled", f"{sent} of {count} sent to {device.name}.")
        except (OSError, RuntimeError) as error:
            raise RuntimeError(f"{sent} of {count} sent to {device.name}. {error}") from error
        else:
            notify("Transfer complete", f"Sent {sent} item{'s' if sent != 1 else ''} to {device.name}.")
        finally:
            if dialog.poll() is None:
                dialog.terminate()


if __name__ == "__main__":
    try:
        send([Path(arg).absolute() for arg in sys.argv[1:]])
    except Cancelled:
        pass
    except (OSError, RuntimeError, ValueError) as error:
        notify("Taildrop failed", str(error))
        sys.exit(1)
