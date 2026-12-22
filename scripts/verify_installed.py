"""Run with the installed wheel's interpreter from outside the source checkout."""

from __future__ import annotations
import importlib.util
import json
import os
import platform
import sys
import tempfile
from importlib.resources import files
from pathlib import Path
from importlib.metadata import version


def check(condition: bool, message: str) -> None:
    if not condition:
        raise RuntimeError(message)


def protect(package: Path) -> None:
    """Refuse every write into the installed package from now on, and prove it."""
    sys.dont_write_bytecode = True

    def deny_package_writes(event, args):
        if event == "open" and isinstance(args[0], (str, bytes)):
            flags = args[2]
            writing = flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC)
            if writing and Path(os.fsdecode(args[0])).resolve().is_relative_to(package):
                raise PermissionError("Installed Rigora package is read-only during verification")
    sys.addaudithook(deny_package_writes)
    try:
        (package / "write-probe").write_bytes(b"denied")
    except PermissionError:
        return
    raise RuntimeError("Package write protection was not enforced")


def check_resources() -> int:
    """The bundled character, script and schemas. Returns how many parts were posed."""
    from rigora.commands import puppet_schema
    from rigora.desktop_pet.pet_script import load_script
    from rigora.puppet.document_io import load_puppet
    from rigora.puppet.runtime import compose_all_drawables, default_parameter_values
    resources = files("rigora") / "resources"
    document = load_puppet(Path(str(resources / "examples/puppet/imeru.puppet")))
    vertices = compose_all_drawables(document, default_parameter_values(document))
    check(vertices and len(vertices) == len(document.drawables), "Not every part was posed")
    load_script(Path(str(resources / "examples/desktop_pet/imeru.petscript.json")))
    for name in ("puppet", "motion", "expression", "physics"):
        published = json.loads((resources / f"schemas/{name}.schema.json").read_text())
        check(puppet_schema(name)["schema"] == published, f"The {name} schema differs")
    return len(vertices)


def check_commands(root: Path) -> Path:
    """Convert a PNG with the shared commands. Returns the new character."""
    from PIL import Image
    from rigora.command_ops import rig_doctor
    from rigora.commands import puppet_from_png, puppet_inspect, puppet_validate
    from rigora.puppet.document_io import load_puppet, save_puppet
    source, converted, roundtrip = (root / name for name in (
        "source.png", "converted.puppet", "roundtrip.puppet"))
    Image.new("RGBA", (32, 32), (120, 60, 30, 255)).save(source)
    puppet_from_png(str(source), str(converted), cell_size=8)
    check(puppet_validate(str(converted))["valid"], "The converted PNG is invalid")
    check(puppet_inspect(str(converted))["size"] == [32, 32], "The converted PNG changed size")
    save_puppet(load_puppet(converted), roundtrip)
    check(puppet_validate(str(roundtrip))["valid"], "The saved copy is invalid")
    check("findings" in rig_doctor(str(converted)), "rig_doctor runs headless")
    return converted


def check_history(converted: Path, root: Path) -> None:
    """Edit, undo, redo and save without a window."""
    from rigora.commands import puppet_validate
    from rigora.puppet.document_io import load_puppet
    from rigora.puppet.document_session import DocumentSession
    session = DocumentSession()
    session.bind(load_puppet(converted), saved=True)
    with session.transaction("Resize") as edited:
        edited.size = (64, 32)
    check(session.dirty and session.undo(), "Headless editor undo failed")
    check(session.document.size == (32, 32) and not session.dirty, "Save point was lost")
    check(session.redo(), "Headless editor redo failed")
    session.save(root / "session.puppet")
    check(puppet_validate(str(session.path))["valid"], "Edited document is invalid")


def check_front_ends() -> None:
    """The MCP server and the host interface answer without Qt."""
    from rigora import host_api
    from rigora.mcp_server import handle_message
    response = handle_message({"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
    tools = {tool["name"] for tool in response["result"]["tools"]}
    check({"puppet_from_png", "puppet_inspect", "puppet_validate", "puppet_schema",
           "psd_preview", "rig_doctor", "export_animation", "job_start", "job_result"} <= tools,
          f"MCP tools: {sorted(tools)}")
    check(host_api.require(1) == host_api.API_VERSION, "host API 1.x")
    loaded = [name for name in sys.modules if name.startswith(("Imervue", "PySide6", "OpenGL"))]
    check(not loaded, f"Headless use imported {loaded[:3]}")


def main() -> None:
    if importlib.util.find_spec("Imervue") is not None:
        raise RuntimeError("Verification requires an environment without Imervue")
    import rigora
    package = Path(rigora.__file__).resolve()
    protect(package.parent)
    drawables = check_resources()
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        check_history(check_commands(root), root)
    check_front_ends()
    optional = ("PySide6", "cv2", "mediapipe", "sounddevice", "pyvirtualcam")
    print(json.dumps({
        "status": "passed",
        "package": str(package),
        "example_drawables": drawables,
        "host_installed": False,
        "gui_imported": False,
        "headless_edit_history": True,
        "version": version("rigora"),
        "python": sys.version,
        "platform": platform.platform(),
        "package_python_writes_denied": True,
        "optional_available": {name: importlib.util.find_spec(name) is not None
                               for name in optional},
    }, indent=2))


if __name__ == "__main__":
    main()
