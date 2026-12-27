"""Fresh install and dependency checks; no real desktop/device changes."""
import io
import tempfile
import unittest
from pathlib import Path
from contextlib import redirect_stdout
from unittest.mock import patch
import check_dependencies as check
import install
import launch

ROOT=Path(__file__).resolve().parents[1]


class ReleaseTests(unittest.TestCase):
    def test_shortcuts_separate_builds_and_backup_existing(self):
        with tempfile.TemporaryDirectory(prefix='DeckMacro test ') as folder:
            base=Path(folder);apps=base/'user data'/'applications';desktop=base/'Desktop'
            apps.mkdir(parents=True);desktop.mkdir()
            (apps/'deckmacro.desktop').write_text('old visual launcher')
            (desktop/'DeckMacro Studio.desktop').write_text('old studio launcher')
            count,backup=install.install_shortcuts(ROOT,'/usr/bin/python3',apps,desktop,base/'backup')
            self.assertEqual(count,4)
            self.assertEqual((backup/'applications/deckmacro.desktop').read_text(),'old visual launcher')
            self.assertEqual((backup/'desktop/DeckMacro Studio.desktop').read_text(),'old studio launcher')
            visual=(apps/'deckmacro.desktop').read_text();studio=(apps/'deckmacro-studio.desktop').read_text()
            self.assertIn(f'Exec="/usr/bin/python3" "{ROOT}/launch.py" deckmacro\n',visual)
            self.assertIn(f'Exec="/usr/bin/python3" "{ROOT}/launch.py" studio\n',studio)
            self.assertIn('Name=DeckMacro Studio\n',studio)
            self.assertNotEqual(visual,studio)
            self.assertEqual((desktop/'DeckMacro.desktop').stat().st_mode&0o777,0o755)
            self.assertEqual((apps/'deckmacro.desktop').stat().st_mode&0o777,0o644)
            self.assertEqual(install.install_shortcuts(ROOT,'/usr/bin/python3',apps,desktop,base/'backup'),(0,None))

    def test_menu_only_and_source_path_with_spaces(self):
        with tempfile.TemporaryDirectory() as folder:
            base=Path(folder);root=base/'DeckMacro With Spaces';root.mkdir()
            for name in ('launch.py','deckmacro.py','deckmacro_studio.py','check_dependencies.py','functions/hold.py','plugins/vision/actions.py'):
                p=root/name;p.parent.mkdir(parents=True,exist_ok=True);p.touch()
            count,backup=install.install_shortcuts(root,'/opt/Python Space/bin/python3',base/'apps')
            self.assertEqual((count,backup),(2,None))
            self.assertIn(f'Exec="/opt/Python Space/bin/python3" "{root}/launch.py" studio\n',
                          (base/'apps'/'deckmacro-studio.desktop').read_text())
            self.assertEqual(install.exec_arg('/a%name'), '"/a%%name"')
            with self.assertRaises(ValueError):install.exec_arg('new\nline')

    def test_symlink_target_is_not_replaced(self):
        with tempfile.TemporaryDirectory() as folder:
            base=Path(folder);apps=base/'apps';apps.mkdir()
            target=base/'unrelated';target.write_text('do not touch')
            (apps/'deckmacro.desktop').symlink_to(target)
            with self.assertRaises(RuntimeError):install.install_shortcuts(ROOT,'/usr/bin/python3',apps)
            self.assertEqual(target.read_text(),'do not touch')
            self.assertTrue((apps/'deckmacro.desktop').is_symlink())

    def test_preview_does_not_require_live_or_vision(self):
        core=[check.Check('Core','Tk',True,'present')]
        live=[check.Check('Live','evdev',False,'missing')]
        optional=[check.Check('Vision','Gst',False,'missing')]
        with patch.object(check,'base_checks',return_value=core),patch.object(check,'live_checks',return_value=live),patch.object(check,'optional_checks',return_value=optional):
            with redirect_stdout(io.StringIO()) as output:
                self.assertEqual(check.main(['--mode','preview']),0)
                self.assertEqual(check.main(['--mode','live']),1)
                self.assertEqual(check.main(['--mode','vision']),1)
            self.assertIn('OPTIONAL / MISSING',output.getvalue())
            self.assertIn('not a live hardware test',output.getvalue())

    def test_both_launchers_route_distinct_apps_and_check_correct_modules(self):
        core=[check.Check('Core','Tk',True,'present')]
        missing=check.Check('Live','evdev',False,'missing')
        with patch.object(launch,'base_checks',return_value=core),patch.object(launch,'module_check',return_value=missing),patch.object(launch.os,'geteuid',return_value=1000):
            self.assertEqual(launch.launch_errors('studio'),[])
            self.assertIn('evdev: missing',launch.launch_errors('deckmacro'))
        for build,name in launch.BUILDS.items():
            with patch.object(launch,'launch_errors',return_value=[]),patch.object(launch.os,'chdir') as cd,patch.object(launch.os,'execv') as execv:
                launch.main([build])
                cd.assert_called_once_with(ROOT)
                execv.assert_called_once_with(launch.sys.executable,[launch.sys.executable,str(ROOT/name)])


if __name__=='__main__':unittest.main()
