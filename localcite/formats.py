"""Portable citation interchange formats. No network, credentials or scraping."""
from __future__ import annotations
from collections import defaultdict
from pathlib import Path
import re
from .model import Reference

class FormatError(ValueError):
    pass

def read_text(path: Path) -> str:
    raw = path.read_bytes()
    for enc in ("utf-8-sig", "utf-16" if raw.startswith((b"\xff\xfe", b"\xfe\xff")) else "gb18030"):
        try: return raw.decode(enc)
        except UnicodeError: pass
    raise FormatError("Unsupported encoding. Convert the file to UTF-8, UTF-16 or GB18030.")

def first(d, *keys):
    for k in keys:
        if d.get(k): return d[k][0]
    return ""

def year(value):
    m = re.search(r"\b(\d{4})\b", value)
    return m.group(1) if m else value.strip()

def from_ris(d):
    sp, ep = first(d,"SP"), first(d,"EP")
    return Reference(
        title=first(d,"TI","T1","CT"), authors=d.get("AU",[]) or d.get("A1",[]),
        year=year(first(d,"PY","Y1","DA")), journal=first(d,"JO","JF","JA","T2","J2"),
        volume=first(d,"VL"), issue=first(d,"IS"), pages=sp+("-"+ep if sp and ep else "") or first(d,"EP"),
        doi=first(d,"DO"), url=first(d,"UR","L1"), abstract=first(d,"AB","N2"),
        keywords=d.get("KW",[]), kind=first(d,"TY") or "GEN", language=first(d,"LA"),
        publisher=first(d,"PB"), accession=first(d,"AN"), notes="\n".join(d.get("N1",[])))

def parse_ris(text):
    result, d, prev = [], defaultdict(list), None
    def flush():
        if d:
            ref=from_ris(d)
            if ref.title: result.append(ref)
    for line in text.splitlines():
        m=re.match(r"^([A-Z][A-Z0-9])\s{0,3}-\s?(.*)$",line)
        if not m:
            if prev and line.strip(): d[prev][-1]+="\n"+line.strip()
            continue
        key, value=m.groups()
        if key=="TY" and d: flush(); d=defaultdict(list)
        if key=="ER": flush(); d=defaultdict(list);prev=None;continue
        d[key].append(value.strip());prev=key
    flush()
    return result

ENW_KIND={"Journal Article":"JOUR","Conference Paper":"CONF","Book":"BOOK","Thesis":"THES","Report":"RPRT","Web Page":"ELEC","Book Section":"CHAP","Patent":"PAT"}
def parse_enw(text):
    result,d,prev=[],defaultdict(list),None
    def flush():
        if first(d,"T"):
            result.append(Reference(title=first(d,"T"),authors=d.get("A",[]),year=year(first(d,"D","8")),
                journal=first(d,"J","B"),volume=first(d,"V"),issue=first(d,"N"),pages=first(d,"P"),
                doi=first(d,"R"),url=first(d,"U"),abstract=first(d,"X"),keywords=d.get("K",[]),
                kind=ENW_KIND.get(first(d,"0"),"GEN"),publisher=first(d,"I"),accession=first(d,"M"),
                language=first(d,"G"),notes="\n".join(d.get("Z",[]))))
    for line in text.splitlines():
        m=re.match(r"^%([0-9A-Za-z])\s+(.*)$",line)
        if not m:
            if prev and line.strip(): d[prev][-1]+="\n"+line.strip()
            continue
        key,value=m.groups()
        if key=="0" and d: flush();d=defaultdict(list)
        d[key].append(value.strip());prev=key
    flush()
    return result

def _balanced(s,i,opening,closing):
    """Return interior text and next index, honoring quotes and escaped characters."""
    level=1; j=i+1; quote=False
    while j<len(s):
        ch=s[j]
        if ch=="\\": j+=2;continue
        if opening=="(" and ch=='"':quote=not quote
        if not quote:
            if ch==opening: level+=1
            elif ch==closing:
                level-=1
                if not level: return s[i+1:j],j+1
        j+=1
    raise FormatError("Unclosed BibTeX entry")

def _bib_value(s,i):
    while i<len(s) and s[i].isspace():i+=1
    if i==len(s):return "",i
    if s[i]=="{":return _balanced(s,i,"{","}")
    if s[i]=='"':
        j=i+1;depth=0
        while j<len(s):
            if s[j]=="\\":j+=2;continue
            if s[j]=="{":depth+=1
            elif s[j]=="}":depth-=1
            elif s[j]=='"' and depth==0:return s[i+1:j],j+1
            j+=1
        raise FormatError("Unclosed quoted BibTeX value")
    m=re.match(r"[^,\s#]+",s[i:]);return (m.group(),i+len(m.group())) if m else ("",i+1)

def _bib_fields(body):
    result={};i=body.find(",")+1
    if i==0:return result
    while i<len(body):
        m=re.match(r"\s*,?\s*([\w-]+)\s*=\s*",body[i:])
        if not m:break
        key=m.group(1).lower();i+=m.end();value,i=_bib_value(body,i)
        while re.match(r"\s*#",body[i:]):
            i+=re.match(r"\s*#\s*",body[i:]).end();more,i=_bib_value(body,i);value+=more
        result[key]=value.strip()
    return result

def _bib_authors(s):
    # Split only top-level ' and ', preserving corporate names in braces.
    out=[];start=0;depth=0;i=0
    while i<len(s):
        if s[i]=="{":depth+=1
        elif s[i]=="}":depth-=1
        elif depth==0 and s[i:i+5].casefold()==" and ":
            out.append(s[start:i].strip("{} "));i+=5;start=i;continue
        i+=1
    out.append(s[start:].strip("{} "))
    return [x for x in out if x]

BIB_KIND={"article":"JOUR","book":"BOOK","inproceedings":"CONF","conference":"CONF","phdthesis":"THES","mastersthesis":"THES","techreport":"RPRT","incollection":"CHAP","misc":"GEN","online":"ELEC"}
def parse_bib(text):
    result=[];pos=0
    while (m:=re.search(r"@([A-Za-z]+)\s*([{(])",text[pos:])):
        kind,opening=m.groups();i=pos+m.end()-1
        body,pos=_balanced(text,i,opening,"}" if opening=="{" else ")")
        if kind.lower() in {"comment","preamble","string"}:continue
        d=_bib_fields(body)
        if not d.get("title"):continue
        result.append(Reference(title=d["title"],authors=_bib_authors(d.get("author","")),year=year(d.get("year","")),
          journal=d.get("journal",d.get("booktitle","")),volume=d.get("volume",""),issue=d.get("number",""),
          pages=d.get("pages","").replace("--","-"),doi=d.get("doi",""),url=d.get("url",""),
          abstract=d.get("abstract",""),keywords=[x.strip() for x in d.get("keywords","").split(",") if x.strip()],
          kind=BIB_KIND.get(kind.lower(),"GEN"),publisher=d.get("publisher",""),language=d.get("language",""),notes=d.get("note","")))
    return result

def load(path):
    path=Path(path); t=read_text(path);ext=path.suffix.lower()
    if ext in {".enw",".endnote"} or re.search(r"^%0\s",t,re.M):result=parse_enw(t)
    elif ext in {".bib",".bibtex"} or re.search(r"^\s*@\w+\s*[{(]",t,re.M):result=parse_bib(t)
    else:result=parse_ris(t)
    if not result:raise FormatError("No usable references found (a title is required).")
    return result

def _line(tag,value):
    return f"{tag}  - {value}" if value else ""

def ris(refs):
    out=[]
    for r in refs:
        sp,sep,ep=r.pages.partition("-")
        lines=[_line("TY",r.kind or "GEN"),_line("TI",r.title),*[_line("AU",x) for x in r.authors],
          _line("PY",r.year),_line("JO",r.journal),_line("VL",r.volume),_line("IS",r.issue),_line("SP",sp),
          _line("EP",ep),_line("DO",r.doi),_line("UR",r.url),_line("AB",r.abstract),*[_line("KW",x) for x in r.keywords],
          _line("LA",r.language),_line("PB",r.publisher),_line("AN",r.accession),_line("N1",r.notes),"ER  -"]
        out.append("\n".join(x for x in lines if x))
    return "\n\n".join(out)+("\n" if out else "")

def enw(refs):
    inverse={v:k for k,v in ENW_KIND.items()};out=[]
    for r in refs:
        fields=[("0",inverse.get(r.kind,"Generic")),("T",r.title),*[("A",x) for x in r.authors],("D",r.year),
          ("J",r.journal),("V",r.volume),("N",r.issue),("P",r.pages),("R",r.doi),("U",r.url),("X",r.abstract),
          *[("K",x) for x in r.keywords],("G",r.language),("I",r.publisher),("M",r.accession),("Z",r.notes)]
        out.append("\n".join(f"%{k} {v}" for k,v in fields if v))
    return "\n\n".join(out)+("\n" if out else "")

def bibtex(refs):
    inverse={v:k for k,v in BIB_KIND.items()};out=[]
    for i,r in enumerate(refs,1):
        fields={"title":r.title,"author":" and ".join(r.authors),"year":r.year,"journal":r.journal,
            "volume":r.volume,"number":r.issue,"pages":r.pages.replace("-","--"),"doi":r.doi,"url":r.url,
            "abstract":r.abstract,"keywords":", ".join(r.keywords),"publisher":r.publisher,"note":r.notes,"language":r.language}
        def safe(v):return v.replace("\n"," ").replace("\r"," ")
        # Protect literal unmatched braces, retaining balanced TeX fragments.
        def braces(v):
            v=safe(v);depth=0
            for c in v:
                if c=="{":depth+=1
                elif c=="}":depth-=1
                if depth<0:break
            return v if depth==0 else v.replace("{",r"\{").replace("}",r"\}")
        out.append("@"+inverse.get(r.kind,"misc")+"{localcite"+str(r.id or i)+",\n"+",\n".join(f"  {k} = {{{braces(v)}}}" for k,v in fields.items() if v)+"\n}")
    return "\n\n".join(out)+("\n" if out else "")
