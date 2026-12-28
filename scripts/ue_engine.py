"""Read-only Windows UE editor selection. Never launch an editor or convert a project."""
import argparse
import json
import os
from pathlib import Path

PREFERENCE = ('5.9','5.8')


def discover():
    """Look only in known install locations and local fixed drives."""
    for version in PREFERENCE:
        value = os.getenv('COS_UE_'+version.replace('.', ''))
        if value:
            yield Path(value)
    if os.name != 'nt':
        return
    import string
    import ctypes
    import winreg
    for version in PREFERENCE:
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                                'SOFTWARE\\EpicGames\\Unreal Engine\\'+version) as k:
                yield Path(winreg.QueryValueEx(k,'InstalledDirectory')[0])
        except (FileNotFoundError, OSError, TypeError):
            pass
    if 'ProgramData' in os.environ:
        path = Path(os.environ['ProgramData'])/'Epic/UnrealEngineLauncher/LauncherInstalled.dat'
        try:
            for item in json.loads(path.read_text(encoding='utf-8-sig'))['InstallationList']:
                if item.get('AppName') in ('UE_5.9','UE_5.8'):
                    yield Path(item['InstallLocation'])
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            pass
    locations = [Path(os.environ['ProgramFiles'])] if 'ProgramFiles' in os.environ else []
    for letter in string.ascii_uppercase:
        drive = letter+':'+os.sep
        if ctypes.windll.kernel32.GetDriveTypeW(drive)==3:  # DRIVE_FIXED
            locations.append(Path(drive))
    for base in locations:
        for version in PREFERENCE:
            yield base/'Epic Games'/('UE_'+version)
            yield base/('UE_'+version)


def installation(root):
    root = root.expanduser().resolve()
    engine = root if root.name.lower()=='engine' else root/'Engine'
    exe = engine/'Binaries/Win64/UnrealEditor-Cmd.exe'
    if not exe.is_file() or exe.stat().st_size==0:
        return None
    info = json.loads((engine/'Build/Build.version').read_text(encoding='utf-8-sig'))
    major,minor,patch = [info[k] for k in ('MajorVersion','MinorVersion','PatchVersion')]
    if not all(type(x) is int and x>=0 for x in (major,minor,patch)):
        return None
    version = f'{major}.{minor}'
    if version not in PREFERENCE:
        return None
    plugin = engine/'Plugins/MovieScene/MovieRenderGraphPSD/MovieRenderGraphPSD.uplugin'
    return dict(version=version,patch=patch,editor=str(exe),psd_descriptor=plugin.is_file())


def plan(roots, project=None, version='auto', require_psd=False):
    installs = {}
    for candidate in roots:
        try:
            item = installation(candidate)
            if item:
                installs.setdefault(item['version'], item)
        except (OSError, ValueError, KeyError, TypeError):
            continue
    if version not in ('auto', *PREFERENCE):
        raise ValueError('Choose auto, 5.9 or 5.8')
    assoc = None
    enabled = None
    if project is not None:
        if not project.is_file() or project.suffix.lower()!='.uproject':
            raise ValueError('Expected an existing .uproject file')
        data = json.loads(project.read_text(encoding='utf-8-sig'))
        assoc = data.get('EngineAssociation')
        if assoc not in PREFERENCE:
            raise ValueError('Unknown project binding. Verify the custom engine before using any copy')
        if version not in ('auto',assoc):
            raise ValueError('Pinned project. Prepare and verify a separate copy in the desired engine')
        enabled = any(x.get('Name')=='MovieRenderGraphPSD' and x.get('Enabled') is True
                      for x in data.get('Plugins',[]))
    selected = assoc or (version if version!='auto' else next((v for v in PREFERENCE if v in installs),None))
    if selected not in installs:
        raise ValueError('No matching installed editor. Supply --root or retain the original project')
    engine = installs[selected]
    psd = selected=='5.9' and engine['psd_descriptor'] and enabled is not False
    if require_psd and not psd:
        raise ValueError('Check UE 5.9, the PSD plugin and its enablement in an isolated project copy')
    return dict(schema='cos-ue-plan-1', installed=list(installs), selected=selected, **engine,
                engine_association=assoc, psd_enabled_in_project=enabled,
                prefer_59_on_separate_copy=assoc=='5.8' and '5.9' in installs and version=='auto',
                note='Local preflight only. Confirm plugins, RHI, active camera and rendered files in the editor.')


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--root',type=Path,action='append',help='Restrict search to an installation root. Repeat to compare.')
    ap.add_argument('--project',type=Path,help='Respect an existing project binding')
    ap.add_argument('--version',choices=('auto',*PREFERENCE),default='auto')
    ap.add_argument('--require-psd',action='store_true')
    args=ap.parse_args()
    try:
        print(json.dumps(plan(args.root or discover(),args.project,args.version,args.require_psd),
                         indent=2,ensure_ascii=False))
    except (ValueError,OSError,AttributeError,TypeError) as e:
        ap.exit(2,'UE_PLAN_BLOCKED '+str(e)+'\n')


if __name__=='__main__':
    main()
