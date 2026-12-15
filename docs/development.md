# Building Solverse PDF Tools

An offline Windows x64 page editor built with PySide6, pikepdf, PDFium and Pillow.
## Run and test

Use 64-bit Python 3.12 and PowerShell from the repository root.

```powershell
py -3.12 -m venv .venv
.venv/Scripts/python -m pip install -r requirements.txt
.venv/Scripts/python src/studio.py
$env:PYTHONPATH = "src"
.venv/Scripts/python -m unittest discover -s tests -v
```

The DLL test runs after the native build. The editor also accepts a mode followed by
file paths, e.g. `Solverse.exe --upload "Resume.pdf" "Photo.jpg"`.
The old Tkinter entry points, spec files and installer scripts are historical.
Use `src/studio.py` and `build.ps1` for v3.

## Packaging

Install Inno Setup 6 and the Windows 10/11 SDK with MakeAppx. Use PowerShell 7.4+
and run `./build.ps1`. The project environment supplies Zig for the x64 COM DLL.
Build products are local to `dist`. Run `dist/Solverse/Solverse.exe --self-test`
to exercise the frozen imports, image conversion, PDF rendering and Qt startup.

Choose one distribution per test machine.

1. **EXE** installs the Start menu app and the classic Solverse PDF Tools submenu.
   Windows 11 users may need **Show more options**. The installer recognizes the
   legacy commands in the default PDF Tools directory.
2. **MSIX** contains the complete app and six IExplorerCommand registrations for the
   modern Windows 11 menu. Match the Publisher in native/package.py to the release
   certificate subject, rebuild, sign with SignTool using SHA-256 and verify before
   distribution. The generated package is unsigned. Windows controls menu placement.

### Local Windows 11 verification

The signed v3 MSIX was tested on Windows 11 build 26300. Right-clicking one or two
PDFs displayed Solverse PDF Tools in the main menu with six commands. Split PDF
opened the single selection. Organize and merge exported both pages in order.
The classic EXE uses a different registration mechanism.

For a one-off test after building, Windows PowerShell 5.1 can run
`native/sign-local.ps1`. It verifies the build checksum, signs a separate package
and removes its temporary signing key. It does not install the app or grant trust.
Use only the verified public test certificate on a designated test machine with
administrator approval. Each run generates a different certificate. Remove unused
test certificates by matching their exact thumbprints in Local Machine → Trusted People.
Use a trusted release identity or Microsoft Store signing for public distribution.

Before publishing, test install, upgrade, multi-selection (including spaces and Unicode),
uninstall, and Explorer refresh on clean Windows systems. Test each distribution separately.
Confirm third-party redistribution notices and licensing, sign release artifacts and
regenerate checksums after signing. Keep locally signed and unsigned MSIX test packages out of public releases.

See [LICENSE](../LICENSE) for the project's non-commercial terms. Third-party libraries
retain their respective licenses.
