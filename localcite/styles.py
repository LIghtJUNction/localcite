"""Plain-text numbered bibliography and citation formats."""
import re
TYPES={"JOUR":"J","BOOK":"M","CHAP":"M","THES":"D","CONF":"C","RPRT":"R","PAT":"P","ELEC":"EB/OL","GEN":"Z"}

def _name(name):
    if "," in name:
        family,given=(p.strip() for p in name.split(",",1))
        return family+" "+"".join(re.findall(r"[A-Za-z]",given) if re.fullmatch(r"(?:[A-Z]\.?\s*)+",given) else [p[0].upper() for p in given.replace("-"," ").split() if p])
    if re.search(r"[\u3400-\u9fff]",name):return name
    chunks=name.split()
    return chunks[-1]+" "+"".join(x[0].upper() for x in chunks[:-1]) if len(chunks)>1 else name

def format_reference(r,style="gbt",number=None):
    authors=", ".join(_name(x) for x in r.authors[:3])
    if len(r.authors)>3:authors+=(", 等" if any(re.search(r"[\u3400-\u9fff]",x) for x in r.authors[:3]) else ", et al.")
    title=r.title.rstrip(".。")
    year=r.year
    if style=="vancouver":
        parts=[authors+"." if authors else "",title+".",r.journal+"." if r.journal else ""]
        yearvol=year+(";" + r.volume if year and r.volume else r.volume)
        if r.issue:yearvol+="("+r.issue+")"
        if r.pages:yearvol+=":"+r.pages
        if yearvol:parts.append(yearvol+".")
        if r.publisher and not r.journal:parts.append(r.publisher+".")
    elif style=="gbt":
        parts=[authors+"." if authors else "",title+"["+TYPES.get(r.kind,"Z")+"]."]
        if r.journal:parts.append(r.journal+(". "+year if year else "")+(", "+r.volume if r.volume else "")+("("+r.issue+")" if r.issue else "")+(": "+r.pages if r.pages else "")+".")
        else:
            if r.publisher:parts.append(r.publisher+",")
            if year:parts.append(year+".")
            if r.pages:parts.append(r.pages+".")
    else:raise ValueError("Unsupported style")
    if r.doi:parts.append("DOI: "+r.doi+".")
    elif r.url:parts.append(r.url+".")
    prefix=f"[{number}] " if number is not None else ""
    return prefix+" ".join(x for x in parts if x).strip()

def bibliography(refs,style="gbt"):
    return "\n".join(format_reference(r,style,i) for i,r in enumerate(refs,1))+("\n" if refs else "")

def citation(numbers,superscript=False):
    nums=sorted(set(int(n) for n in numbers))
    if not nums or min(nums)<1:raise ValueError("Citation numbers must be positive")
    runs=[];start=last=nums[0]
    for n in nums[1:]:
        if n==last+1:last=n
        else:runs.append(f"{start}–{last}" if last>start+1 else f"{start},{last}" if last>start else str(start));start=last=n
    runs.append(f"{start}–{last}" if last>start+1 else f"{start},{last}" if last>start else str(start))
    text="["+",".join(runs)+"]"
    if not superscript:return text
    # Unicode superscript, portable for plain text; not a Word field.
    return text.translate(str.maketrans("0123456789[]–,","⁰¹²³⁴⁵⁶⁷⁸⁹⁽⁾⁻˒"))
