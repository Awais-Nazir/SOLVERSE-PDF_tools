"""Generate classic Explorer verbs and the optional full MSIX."""
from pathlib import Path
import sys
import shutil
from PIL import Image

sys.path.insert(0, "src")
from version import VERSION

root = Path("build/identity")
shutil.copytree("dist/Solverse", root, dirs_exist_ok=True)
shutil.copy("build/SolverseMenu.dll", root)
shutil.copy("LICENSE", root)
shutil.copytree("native/licenses", root / "licenses", dirs_exist_ok=True)
logo = Image.open("src/logo.png")
for size in (44, 50, 150):
    logo.resize((size, size)).save(root / f"logo{size}.png")
modes = ["organize","extract","split","compress","upload","images"]
titles = ["Organize and merge","Extract pages","Split PDF","Compress PDF","Prepare for upload","Export images"]
ids = [f"7D7B810{i}-AF7D-4DA2-8252-B2C426FDD3BC" for i in range(6)]
classes, items, registry = [], [], []


def reg(key, value, name=""):
    registry.append(f'Root: HKLM64; Subkey: "Software\\Classes\\{key}"; ValueType: string; ValueName: "{name}"; ValueData: "{value}"; Flags: uninsdeletekey')


for guid in ids:
    key = "CLSID\\{{" + guid + "}"
    reg(key, "Solverse PDF Tools")
    reg(key + r"\InprocServer32", r"{app}\SolverseMenu.dll")
    reg(key + r"\InprocServer32", "Apartment", "ThreadingModel")
    classes.append(f'<com:Class Id="{guid}" Path="SolverseMenu.dll" ThreadingModel="STA"/>')

for extension in (".pdf",".jpg",".jpeg",".png",".webp",".bmp"):
    key = rf"SystemFileAssociations\{extension}\shell\SolversePDF"
    reg(key, "Solverse PDF Tools", "MUIVerb")
    reg(key, r"{app}\Solverse.exe", "Icon")
    reg(key, "", "SubCommands")
    reg(key, "Player", "MultiSelectModel")
    items.append(f'<desktop5:ItemType Type="{extension}">')
    for i in range(6) if extension == ".pdf" else [0,4]:
        verb = key + rf"\shell\{i:02}{modes[i]}"
        reg(verb, titles[i], "MUIVerb")
        reg(verb, "Player", "MultiSelectModel")
        reg(verb, "{{" + ids[i] + "}", "ExplorerCommandHandler")
        items.append(f'<desktop5:Verb Id="{modes[i]}{extension[1:]}" Clsid="{ids[i]}"/>')
    items.append('</desktop5:ItemType>')

Path("build/menu.iss").write_text("\n".join(registry), encoding="utf-8")
Path("build/version.iss").write_text(f'#define Version "{VERSION}"')
(root / "AppxManifest.xml").write_text(f"""<?xml version="1.0" encoding="utf-8"?>
<Package xmlns="http://schemas.microsoft.com/appx/manifest/foundation/windows10"
 xmlns:uap="http://schemas.microsoft.com/appx/manifest/uap/windows10"
 xmlns:uap10="http://schemas.microsoft.com/appx/manifest/uap/windows10/10"
 xmlns:desktop4="http://schemas.microsoft.com/appx/manifest/desktop/windows10/4"
 xmlns:desktop5="http://schemas.microsoft.com/appx/manifest/desktop/windows10/5"
 xmlns:com="http://schemas.microsoft.com/appx/manifest/com/windows10"
 xmlns:rescap="http://schemas.microsoft.com/appx/manifest/foundation/windows10/restrictedcapabilities"
 IgnorableNamespaces="uap uap10 desktop4 desktop5 com rescap">
 <Identity Name="Solverse.PDFTools" Publisher="CN=Solverse" Version="{VERSION}.0" ProcessorArchitecture="x64"/>
 <Properties>
  <DisplayName>Solverse PDF Tools</DisplayName><PublisherDisplayName>Solverse</PublisherDisplayName>
  <Logo>logo50.png</Logo>
 </Properties>
 <Dependencies><TargetDeviceFamily Name="Windows.Desktop" MinVersion="10.0.19041.0" MaxVersionTested="10.0.26100.0"/></Dependencies>
 <Resources><Resource Language="en-us"/></Resources>
 <Applications>
  <Application Id="Solverse" Executable="Solverse.exe" EntryPoint="Windows.FullTrustApplication">
   <uap:VisualElements DisplayName="Solverse PDF Tools" Description="Offline PDF editor"
     Square150x150Logo="logo150.png" Square44x44Logo="logo44.png" BackgroundColor="transparent"/>
   <Extensions>
    <com:Extension Category="windows.comServer"><com:ComServer><com:SurrogateServer DisplayName="Solverse PDF Tools">
     {" ".join(classes)}
    </com:SurrogateServer></com:ComServer></com:Extension>
    <desktop4:Extension Category="windows.fileExplorerContextMenus">
     <desktop4:FileExplorerContextMenus>{" ".join(items)}</desktop4:FileExplorerContextMenus>
    </desktop4:Extension>
   </Extensions>
  </Application>
 </Applications>
 <Capabilities><rescap:Capability Name="runFullTrust"/></Capabilities>
</Package>""", encoding="utf-8")
