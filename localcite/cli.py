from __future__ import annotations
import argparse,sys,json
from pathlib import Path
from dataclasses import asdict
from . import __version__
from .library import Library
from .formats import load,ris,enw,bibtex,FormatError
from .styles import bibliography
def main(argv=None):
    p=argparse.ArgumentParser(prog="localcite",description="Local reference management, no account required.")
    p.add_argument("--library",help="SQLite library path");p.add_argument("--version",action="version",version=__version__)
    sub=p.add_subparsers(dest="command")
    imp=sub.add_parser("import");imp.add_argument("paths",nargs="+");imp.add_argument("--source",default="");imp.add_argument("--group")
    ls=sub.add_parser("list");ls.add_argument("--query",default="");ls.add_argument("--group");ls.add_argument("--json",action="store_true")
    exp=sub.add_parser("export");exp.add_argument("path");exp.add_argument("--format",choices=["ris","enw","bib","gbt","vancouver"],default="ris");exp.add_argument("--query",default="");exp.add_argument("--group")
    grp=sub.add_parser("groups")
    b=sub.add_parser("backup");b.add_argument("path")
    sub.add_parser("gui")
    a=p.parse_args(argv)
    if a.command in (None,"gui"):
        from .gui import main as gui
        return gui(a.library)
    try:
        with Library(a.library) as lib:
            if a.command=="import":
                gid=lib.group(a.group) if a.group else None
                for path in a.paths:
                    refs=load(path);added,dupes,_=lib.import_refs(refs,a.source,Path(path).name,gid)
                    print(f"{path}: {added} added, {dupes} duplicates")
            elif a.command=="groups":
                for g in lib.groups():print(g["name"],g["count"],sep="\t")
            elif a.command=="backup":
                lib.backup(a.path);print(a.path)
            else:
                gid=None
                if a.group:
                    matches=[g["id"] for g in lib.groups() if g["name"]==a.group]
                    if not matches:raise ValueError("Group not found")
                    gid=matches[0]
                refs=lib.find(a.query,gid)
                if a.command=="list":
                    if a.json:print(json.dumps([asdict(x) for x in refs],ensure_ascii=False,indent=2))
                    else:
                        for r in refs:print(r.id,r.year,r.title,sep="\t")
                else:
                    text={"ris":ris,"enw":enw,"bib":bibtex}.get(a.format)
                    result=text(refs) if text else bibliography(refs,a.format)
                    with open(a.path,"x",encoding="utf-8") as f:f.write(result)
                    print(f"{len(refs)} references exported to {a.path}")
        return 0
    except (OSError,ValueError,FormatError) as e:print(f"localcite: {e}",file=sys.stderr);return 1
if __name__=="__main__":raise SystemExit(main())
