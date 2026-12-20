import tempfile,unittest,sqlite3,subprocess,sys
from pathlib import Path
from localcite.model import Reference, normalize_doi
from localcite.library import Library
from localcite.formats import parse_ris,parse_enw,parse_bib,ris,enw,bibtex,load,FormatError
from localcite.styles import bibliography,citation

A=Reference("煤矿瓦斯爆炸风险研究",["李某","Smith, Alex B."],"2024","Journal of Safety","11","2","10-20","https://doi.org/10.1000/ABC",keywords=["安全","risk"],abstract="Line 1\nLine 2",language="zh")
B=Reference("Engineering safety",["Brown, Kim"],"2025","Journal of Engineering",doi="10.1000/b")

class Formats(unittest.TestCase):
    def test_ris_roundtrip(self):
        x=parse_ris(ris([A,B]));self.assertEqual(len(x),2);self.assertEqual(x[0].doi,"10.1000/abc");self.assertEqual(x[0].abstract,A.abstract);self.assertEqual(x[0].authors,A.authors);self.assertEqual(x[0].pages,A.pages)
    def test_ris_alternative_tags(self):
        x=parse_ris("TY  - JOUR\nT1  - An article\nA1  - Jane Doe\nY1  - 2025/04/01\nJF  - A journal\nN2  - Summary\nER  -\n")[0]
        self.assertEqual((x.title,x.authors,x.year,x.journal,x.abstract),("An article",["Jane Doe"],"2025","A journal","Summary"))
    def test_ris_without_end(self):
        self.assertEqual(len(parse_ris("TY  - JOUR\nTI  - Example")),1)
    def test_enw_roundtrip(self):
        r=parse_enw(enw([A,B]));self.assertEqual(len(r),2);self.assertEqual(r[0].authors,A.authors);self.assertEqual(r[0].keywords,A.keywords);self.assertEqual(r[0].year,A.year)
    def test_bibtex_nested(self):
        r=parse_bib('@article{a,title={An {AI} study},author={Smith, A and {Research and Development Group}},year=2024,journal="Some Journal",doi={10.1000/a}}')[0]
        self.assertEqual(r.title,"An {AI} study");self.assertEqual(r.authors,["Smith, A","Research and Development Group"]);self.assertEqual(r.year,"2024")
    def test_bibtex_roundtrip(self):
        r=parse_bib(bibtex([A,B]));self.assertEqual(len(r),2);self.assertEqual(r[0].doi,A.doi);self.assertEqual(r[0].pages,A.pages);self.assertEqual(r[0].authors,A.authors)
    def test_gb18030(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/"chinese.enw";p.write_bytes(enw([A]).encode("gb18030"));self.assertEqual(load(p)[0].title,A.title)
    def test_invalid(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/"bad.ris";p.write_text("No reference")
            with self.assertRaises(FormatError):load(p)
    def test_doi(self):self.assertEqual(normalize_doi(" DOI: 10.123/Foo "),"10.123/foo")

class Storage(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.lib=Library(Path(self.tmp.name)/"library.db")
    def tearDown(self):
        self.lib.close();self.tmp.cleanup()
    def test_sources_and_dedup(self):
        g=self.lib.group("Coal mine");a,d,ids=self.lib.import_refs([A,B],"WoS","a.ris",g)
        self.assertEqual((a,d),(2,0));a,d,ids2=self.lib.import_refs([A],"EI","a2.ris",g)
        self.assertEqual((a,d,ids2),(0,1,[ids[0]]));self.assertEqual(len(self.lib.provenance(ids[0])),2);self.assertEqual(len(self.lib.find(group=g)),2)
    def test_enrichment(self):
        p=Reference(A.title,year=A.year)
        self.lib.import_refs([p],"A");a,d,ids=self.lib.import_refs([A],"B")
        self.assertEqual((a,d),(0,1));self.assertEqual(self.lib.get(ids[0]).doi,A.doi)
    def test_distinct_dois(self):
        self.lib.import_refs([A,Reference(A.title,year=A.year,doi="10.1000/other")]);self.assertEqual(len(self.lib.find()),2)
    def test_search(self):
        self.lib.import_refs([A,B]);self.assertEqual(len(self.lib.find("瓦斯")),1);self.assertEqual(len(self.lib.find("Smith 2024")),1)
        self.assertEqual(len(self.lib.find("%")),0);self.assertEqual(len(self.lib.find("' OR 1=1")),0)
    def test_group_operations(self):
        g=self.lib.group("A");_,_,ids=self.lib.import_refs([A,B],group=g);self.lib.rename_group(g,"B");self.lib.remove_from_group(g,[ids[0]])
        self.assertEqual(len(self.lib.find(group=g)),1);self.lib.delete_group(g);self.assertEqual(len(self.lib.find()),2)
    def test_update_and_delete(self):
        _,_,ids=self.lib.import_refs([A]);r=self.lib.get(ids[0]);r.notes="My note";self.lib.update(r)
        self.assertEqual(self.lib.get(r.id).notes,"My note");self.lib.delete(ids);self.assertFalse(self.lib.find())
    def test_backup(self):
        self.lib.import_refs([A]);p=Path(self.tmp.name)/"backup.db";self.lib.backup(p)
        with Library(p) as l:self.assertEqual(l.find()[0].title,A.title)
        with self.assertRaises(FileExistsError):self.lib.backup(p)
    def test_transaction_rollback(self):
        with self.assertRaises(ValueError):self.lib.import_refs([A,Reference("")])
        self.assertFalse(self.lib.find())

class Styles(unittest.TestCase):
    def test_numbered(self):
        x=bibliography([A,B]);self.assertIn("[1] ",x);self.assertIn("[2] ",x);self.assertIn("[J].",x);self.assertIn("DOI: 10.1000/abc.",x)
    def test_vancouver(self):self.assertIn("2024;11(2):10-20.",bibliography([A],"vancouver"))
    def test_cite(self):
        self.assertEqual(citation([1,2,3,5,7,8]),"[1–3,5,7,8]")
        self.assertEqual(citation([1,2],True),"⁽¹˒²⁾")
        with self.assertRaises(ValueError):citation([])
    def test_cli(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);(p/"in.ris").write_text(ris([A,B]));base=[sys.executable,"-m","localcite","--library",str(p/"db")]
            subprocess.run(base+["import",str(p/"in.ris"),"--group","test"],check=True,capture_output=True)
            l=subprocess.run(base+["list","--group","test","--json"],check=True,capture_output=True,text=True)
            self.assertIn("Engineering safety",l.stdout)
            subprocess.run(base+["export",str(p/"out.enw"),"--format","enw"],check=True,capture_output=True)
            self.assertEqual(len(load(p/"out.enw")),2)

if __name__=="__main__":unittest.main()
