"""Regression coverage: infrastructure."""
from __future__ import annotations

import docker_entrypoint
import os
import tempfile
import unittest
from pathlib import Path
from scripts.check_workflow_smoke import WORKFLOW, check_workflow
from unittest.mock import patch
from .support import ROOT


# Current repository

class CurrentRepositoryTests(unittest.TestCase):
    def test_redundancy_audit_reports_candidates_without_deletion(self):
        from scripts.audit_code_redundancy import audit
        report=audit({'app/a.py':'def first(x):\n    y=x+1\n    return y\n',
                      'app/b.py':'def second(x):\n    y=x+1\n    return y\n',
                      'app/templates/card.html':'{{ first(1) }}',
                      'validation/a.py':'from app.a import first'})
        self.assertEqual(report['python_functions'],2)
        self.assertEqual(len(report['identical_python_bodies']),1)
        self.assertEqual([row['name'] for row in report['low_reference_candidates']],['second'])
        self.assertFalse(report['automatic_deletion_safe'])

    def test_shared_option_markup_retains_selection_and_escapes_labels(self):
        from jinja2 import Environment, FileSystemLoader, select_autoescape
        env=Environment(loader=FileSystemLoader(str(ROOT/'app/templates')),autoescape=select_autoescape())
        options=env.get_template('_form_fields.html').module.choice_options
        self.assertEqual(str(options([('a','A & B'),('b','<B>')],'b')),
                         '<option value="a" >A &amp; B</option><option value="b" selected>&lt;B&gt;</option>')
        self.assertEqual(str(options([(1,'January'),(2,'February')],2)).count('selected'),1)

    def test_codebase_measurement_keeps_production_and_validation_separate(self):
        from scripts.measure_codebase import inventory, BASELINE_BYTES, TARGET_BYTES
        report=inventory([
            ('app/web.py',100),('app/verify_installation.py',20),
            ('app/static/app.js',30),('app/static/style.css',40),
            ('app/templates/home.html',50),('wsgi.py',10),
            ('docker_entrypoint.py',5),('app/static/dashboard-sections.json',200),
            ('validation/example.py',300),('scripts/example.py',400),
            ('bundle/catalog.json',500),('.github/workflows/build.yml',600)])
        self.assertEqual(report['production_bytes'],255)
        self.assertEqual(report['production_files'],7)
        self.assertEqual(report['audit_only_bytes'],20)
        self.assertEqual(report['runtime_and_shared_bytes'],235)
        self.assertEqual(report['delta_bytes'],255-BASELINE_BYTES)
        self.assertEqual(report['remaining_to_target'],0)
        self.assertEqual(TARGET_BYTES,BASELINE_BYTES//2)
        self.assertEqual(report['groups']['bundled_data']['bytes'],500)
        self.assertEqual(report['groups']['tests']['bytes'],300)
        self.assertEqual(report['production'][0]['path'],'app/web.py')

    def test_old_import_modules_are_retired(self):
        for name in ('app/artwork.py', 'app/migration.py',
                     'scripts/build_bundled_catalog.py'):
            with self.subTest(name=name):
                self.assertFalse((ROOT / name).exists())

    def test_current_bundle_and_active_backup_engine_remain(self):
        for name in ('bundle/catalog.json', 'bundle/artwork-groups/manifest.json',
                     'app/seed.py', 'app/restore.py', 'app/sqlite_backup.py',
                     'validation/data_management.py'):
            with self.subTest(name=name):
                self.assertTrue((ROOT / name).is_file())

    def test_hemisphere_sidebar_replaced_previous_header_form(self):
        template = (ROOT / 'app/templates/collection.html').read_text()
        web = (ROOT / 'app/web.py').read_text()
        self.assertIn('name="hemisphere"', template)
        self.assertIn('class="collection-layout"', template)
        self.assertNotIn('hemisphere-switch', template)
        self.assertNotIn("@app.post('/collections/hemisphere')", web)

    def test_offscreen_drawer_and_overview_exclusion_are_wired(self):
        page = (ROOT / 'app/templates/collection.html').read_text()
        javascript = (ROOT / 'app/static/app.js').read_text()
        css = (ROOT / 'app/static/style.css').read_text()
        overview_page = (ROOT / 'app/templates/home.html').read_text()
        web = (ROOT / 'app/web.py').read_text()
        self.assertIn('id="filter-drawer-toggle"', page)
        self.assertIn('id="filter-drawer-backdrop" hidden', page)
        self.assertIn('filterDrawerToggle.addEventListener', javascript)
        self.assertIn("filters.toggleAttribute('inert', !open)", javascript)
        self.assertIn('translateX(calc(-100% - 6px))', css)
        self.assertIn("overview_totals(collection_stats)", web)
        self.assertIn("cat in ('fish','bugs','deepsea','fossil','art')", (ROOT / 'app/dashboard.py').read_text())
        self.assertIn('overview_percent', overview_page)
        self.assertNotIn("stats.values()|sum(attribute='total')", overview_page)

    def test_no_old_catalog_import_messages_in_user_facing_templates(self):
        for name in ('auth.html', 'home.html', 'event_recipes.html'):
            with self.subTest(name=name):
                text = (ROOT / 'app/templates' / name).read_text()
                self.assertNotIn('import a catalog', text.lower())
                self.assertNotIn('import your existing zip', text.lower())


# Docker entrypoint

class DockerEntrypointTests(unittest.TestCase):
    def test_rejects_other_data_paths_before_root_repair(self):
        for invalid in ('/', '/etc', '/opt', '/data/../etc'):
            with self.subTest(invalid=invalid):
                with patch.dict(os.environ, {'DATA_DIR': invalid}):
                    with self.assertRaisesRegex(RuntimeError, 'DATA_DIR must be /data'):
                        docker_entrypoint._storage_path()

    @unittest.skipUnless(hasattr(os, "getuid"), "POSIX container storage permissions")
    def test_storage_repair_skips_symlinks_to_outside_files(self):
        with tempfile.TemporaryDirectory() as root:
            root = Path(root)
            storage = root / 'data'
            storage.mkdir()
            (storage / 'artwork').mkdir()
            (storage / 'artwork' / 'example.webp').write_bytes(b'image bytes')
            outside = root / 'outside'
            outside.mkdir()
            (outside / 'private.txt').write_text('unrelated host data')
            (storage / 'outside-link').symlink_to(outside, target_is_directory=True)
            (storage / 'file-link').symlink_to(outside / 'private.txt')
            # Testing with the current UID (avoids needing root privileges).
            docker_entrypoint.prepare_storage(storage, os.getuid(), os.getgid())
            self.assertEqual((outside / 'private.txt').read_text(), 'unrelated host data')
            self.assertTrue((storage / 'outside-link').is_symlink())
            self.assertTrue((storage / 'file-link').is_symlink())

    @unittest.skipUnless(hasattr(os, "getuid"), "POSIX container storage permissions")
    def test_creates_storage_and_preserves_files(self):
        with tempfile.TemporaryDirectory() as temp:
            storage = Path(temp) / 'data'
            docker_entrypoint.prepare_storage(storage, os.getuid(), os.getgid())
            saved = storage / 'tracker.sqlite3'
            saved.write_bytes(b'previous data')
            saved.chmod(0o400)
            storage.chmod(0o500)
            docker_entrypoint.prepare_storage(storage, os.getuid(), os.getgid())
            self.assertEqual(saved.read_bytes(), b'previous data')
            self.assertTrue(saved.stat().st_mode & 0o200)
            self.assertTrue(os.access(storage, os.W_OK | os.X_OK))


# Workflow smoke

class WorkflowSmokeTests(unittest.TestCase):
    def test_workflow_scripts_compile(self):
        blocks, scripts = check_workflow()
        self.assertGreaterEqual(blocks, 2)
        self.assertGreaterEqual(scripts, 2)

    def test_rejects_regression_in_dashboard_assertion(self):
        text = WORKFLOW.read_text(encoding='utf-8')
        corrected = "                  assert html.index(b'YOUR ISLAND JOURNAL')"
        self.assertIn(corrected, text)
        broken = text.replace(corrected, corrected[4:], 1)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'broken.yml'
            path.write_text(broken, encoding='utf-8')
            with self.assertRaises(IndentationError):
                check_workflow(path)


if __name__ == "__main__":
    unittest.main()
