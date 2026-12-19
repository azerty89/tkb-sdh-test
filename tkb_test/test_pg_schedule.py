from unittest import TestCase, skipUnless
from unittest.mock import patch
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory
import shared_schedule as shared


class PgTests(TestCase):
    def test_no_fallback(self):
        with patch.object(shared,"database_url",return_value="postgresql://localhost:1/invalid"), patch.object(shared.sqlite3,"connect") as local:
            with self.assertRaises(OSError):
                shared.transact("demo")
            local.assert_not_called()

    @skipUnless(find_spec("pgserver"), "requires local pgserver test package")
    def test_postgres(self):
        import subprocess
        pg = Path(find_spec("pgserver").origin).parent/"pginstall"/"bin"
        with TemporaryDirectory() as tmp:
            subprocess.run([pg/"initdb","-D",tmp,"--no-locale","-E","UTF8"],check=True,capture_output=True)
            sql = Path(__file__).with_name("supabase_test.sql").read_text()
            migration = " ".join(line for line in sql.splitlines() if not line.startswith("--"))
            commands = (migration+"\n")*2 + """INSERT INTO tkb_sdh_test.calendar(source,rev,body) VALUES ('demo','1','Lịch thử') ON CONFLICT (source) DO NOTHING;
UPDATE tkb_sdh_test.calendar SET rev='2' WHERE source='demo' AND rev='1';
UPDATE tkb_sdh_test.calendar SET rev='3' WHERE source='demo' AND rev='1';
SELECT rev,body FROM tkb_sdh_test.calendar;
"""
            result = subprocess.run([pg/"postgres","--single","-D",tmp,"postgres"],
                                    input=commands,text=True,capture_output=True,check=True)
            self.assertNotIn("ERROR",result.stderr)
            self.assertIn('rev = "2"',result.stdout)
            self.assertIn('body = "Lịch thử"',result.stdout)
