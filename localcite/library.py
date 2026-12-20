from __future__ import annotations
from contextlib import contextmanager
from pathlib import Path
from datetime import datetime, timezone
from dataclasses import asdict
import json, os, sqlite3
from .model import Reference, normalize_doi, fingerprint

def default_path():
    return Path(os.environ.get("XDG_DATA_HOME",Path.home()/".local/share"))/"localcite"/"library.sqlite3"

FIELDS=tuple(k for k in Reference.__dataclass_fields__ if k!="id")
LIST_FIELDS={"authors","keywords"}

class Library:
    def __init__(self,path=None):
        self.path=Path(path or default_path()).expanduser()
        self.path.parent.mkdir(parents=True,exist_ok=True)
        self.db=sqlite3.connect(self.path,timeout=10)
        self.db.row_factory=sqlite3.Row
        self.db.execute("PRAGMA foreign_keys=ON")
        self.db.execute("PRAGMA journal_mode=WAL")
        with self.db:
            self.db.executescript("""
            CREATE TABLE IF NOT EXISTS refs(
              id INTEGER PRIMARY KEY, title TEXT NOT NULL, authors TEXT NOT NULL DEFAULT '[]',
              year TEXT NOT NULL DEFAULT '',journal TEXT NOT NULL DEFAULT '',volume TEXT NOT NULL DEFAULT '',
              issue TEXT NOT NULL DEFAULT '',pages TEXT NOT NULL DEFAULT '',doi TEXT NOT NULL DEFAULT '',
              url TEXT NOT NULL DEFAULT '',abstract TEXT NOT NULL DEFAULT '',keywords TEXT NOT NULL DEFAULT '[]',
              kind TEXT NOT NULL DEFAULT 'GEN',language TEXT NOT NULL DEFAULT '',publisher TEXT NOT NULL DEFAULT '',
              accession TEXT NOT NULL DEFAULT '',notes TEXT NOT NULL DEFAULT '',attachment TEXT NOT NULL DEFAULT '',
              fingerprint TEXT NOT NULL,created TEXT NOT NULL,modified TEXT NOT NULL);
            CREATE UNIQUE INDEX IF NOT EXISTS refs_doi ON refs(doi) WHERE doi<>'';
            CREATE INDEX IF NOT EXISTS refs_fingerprint ON refs(fingerprint);
            CREATE TABLE IF NOT EXISTS groups(id INTEGER PRIMARY KEY,name TEXT UNIQUE NOT NULL);
            CREATE TABLE IF NOT EXISTS membership(group_id INTEGER NOT NULL REFERENCES groups(id) ON DELETE CASCADE,
              ref_id INTEGER NOT NULL REFERENCES refs(id) ON DELETE CASCADE,PRIMARY KEY(group_id,ref_id));
            CREATE TABLE IF NOT EXISTS provenance(ref_id INTEGER NOT NULL REFERENCES refs(id) ON DELETE CASCADE,
              source TEXT NOT NULL, filename TEXT NOT NULL, imported TEXT NOT NULL, PRIMARY KEY(ref_id,source,filename));
            PRAGMA user_version=1;
            """)
    def close(self):self.db.close()
    def __enter__(self):return self
    def __exit__(self,*_):self.close()
    @staticmethod
    def _now():return datetime.now(timezone.utc).isoformat()
    def _values(self,ref):
        d=asdict(ref);d["doi"]=normalize_doi(ref.doi)
        return [json.dumps(d[k],ensure_ascii=False) if k in LIST_FIELDS else d[k] for k in FIELDS]
    def _object(self,row):
        d={k:json.loads(row[k]) if k in LIST_FIELDS else row[k] for k in FIELDS};return Reference(id=row["id"],**d)
    def get(self,id):
        row=self.db.execute("SELECT * FROM refs WHERE id=?",(id,)).fetchone()
        if row is None:raise KeyError(id)
        return self._object(row)
    def groups(self):
        return list(self.db.execute("SELECT g.id,g.name,count(m.ref_id) AS count FROM groups g LEFT JOIN membership m ON m.group_id=g.id GROUP BY g.id ORDER BY g.name COLLATE NOCASE"))
    def group(self,name):
        name=name.strip()
        if not name:raise ValueError("Group name cannot be empty")
        with self.db:
            self.db.execute("INSERT OR IGNORE INTO groups(name) VALUES(?)",(name,))
            return self.db.execute("SELECT id FROM groups WHERE name=?",(name,)).fetchone()[0]
    def rename_group(self,gid,name):
        if not name.strip():raise ValueError("Group name cannot be empty")
        with self.db:self.db.execute("UPDATE groups SET name=? WHERE id=?",(name.strip(),gid))
    def delete_group(self,gid):
        with self.db:self.db.execute("DELETE FROM groups WHERE id=?",(gid,))
    def add_to_group(self,gid,ids):
        with self.db:self.db.executemany("INSERT OR IGNORE INTO membership VALUES(?,?)",[(gid,i) for i in ids])
    def remove_from_group(self,gid,ids):
        with self.db:self.db.executemany("DELETE FROM membership WHERE group_id=? AND ref_id=?",[(gid,i) for i in ids])
    def find(self,q="",group=None):
        args=[];where=[]
        sql="SELECT r.* FROM refs r"
        if group is not None:
            sql+=" JOIN membership m ON m.ref_id=r.id";where.append("m.group_id=?");args.append(group)
        for term in q.strip().split():
            # Literal query, no user-input SQL or wildcard injection.
            val="%"+term.replace("\\","\\\\").replace("%","\\%").replace("_","\\_")+"%"
            where.append("(r.title LIKE ? ESCAPE '\\' OR r.authors LIKE ? ESCAPE '\\' OR r.doi LIKE ? ESCAPE '\\' OR r.journal LIKE ? ESCAPE '\\' OR r.keywords LIKE ? ESCAPE '\\' OR r.year LIKE ? ESCAPE '\\' OR r.abstract LIKE ? ESCAPE '\\')")
            args.extend([val]*7)
        if where:sql+=" WHERE "+" AND ".join(where)
        sql+=" ORDER BY r.year DESC,r.title COLLATE NOCASE,r.id"
        return [self._object(r) for r in self.db.execute(sql,args)]
    def provenance(self,id):
        return list(self.db.execute("SELECT source,filename,imported FROM provenance WHERE ref_id=? ORDER BY source,filename",(id,)))
    def import_refs(self,refs,source="",filename="",group=None):
        added=duplicates=0;ids=[];now=self._now()
        with self.db:
            for ref in refs:
                if not ref.title.strip():raise ValueError("A title is required")
                doi=normalize_doi(ref.doi);fp=fingerprint(ref)
                row=self.db.execute("SELECT * FROM refs WHERE doi=?",(doi,)).fetchone() if doi else None
                if not row:
                    # Without a DOI, match only a normalized title and a real year.
                    if ref.year:
                        row=self.db.execute("SELECT * FROM refs WHERE fingerprint=? AND (doi='' OR ?='') LIMIT 1",(fp,doi)).fetchone()
                if row:
                    rid=row["id"];duplicates+=1
                    # Enrich empty fields only; never overwrite existing metadata.
                    existing=self._object(row)
                    for key in FIELDS:
                        if not getattr(existing,key) and getattr(ref,key):setattr(existing,key,getattr(ref,key))
                    self.db.execute("UPDATE refs SET "+",".join(k+"=?" for k in FIELDS)+",fingerprint=?,modified=? WHERE id=?",
                                    [*self._values(existing),fingerprint(existing),now,rid])
                else:
                    cur=self.db.execute("INSERT INTO refs("+",".join(FIELDS)+",fingerprint,created,modified) VALUES("+",".join("?" for _ in range(len(FIELDS)+3))+")",
                                        [*self._values(ref),fp,now,now])
                    rid=cur.lastrowid;added+=1
                ids.append(rid)
                if source or filename:self.db.execute("INSERT OR IGNORE INTO provenance VALUES(?,?,?,?)",(rid,source,filename,now))
                if group is not None:self.db.execute("INSERT OR IGNORE INTO membership VALUES(?,?)",(group,rid))
        return added,duplicates,list(dict.fromkeys(ids))
    def update(self,ref):
        if ref.id is None or not ref.title.strip():raise ValueError("Existing ID and title required")
        with self.db:
            self.db.execute("UPDATE refs SET "+",".join(k+"=?" for k in FIELDS)+",fingerprint=?,modified=? WHERE id=?",
                            [*self._values(ref),fingerprint(ref),self._now(),ref.id])
    def delete(self,ids):
        with self.db:self.db.executemany("DELETE FROM refs WHERE id=?",[(i,) for i in ids])
    def backup(self,path):
        path=Path(path).expanduser()
        if path.resolve()==self.path.resolve():raise ValueError("Choose a different backup path")
        path.parent.mkdir(parents=True,exist_ok=True)
        if path.exists():raise FileExistsError(str(path))
        with sqlite3.connect(path) as target:self.db.backup(target)
