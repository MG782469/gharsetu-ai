"""Audit local scheme evidence or stage a local government PDF for page-by-page review."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
CATALOG = json.loads((ROOT/'data/housing.json').read_text(encoding='utf-8'))


def audit():
    pdfs=set()
    rows=[]
    for key,d in CATALOG.items():
        refs={}
        for topic,item in d["evidence"].items():
            src=item["source"]
            url=urlsplit(src)
            if url.scheme!="https" or not url.hostname or not (url.hostname.endswith((".gov.in",".nic.in"))):
                raise ValueError((key,topic,src))
            if not item["en"].strip() or not item["hi"].strip():
                raise ValueError((key,topic))
            if ".pdf" in src.lower():
                base,sep,page=src.partition("#page=")
                if sep and (not page.isdigit() or int(page)<1):
                    raise ValueError((key,topic,"Missing PDF page"))
                pdfs.add(base)
                refs[src]="p. "+page if sep else "Full document"
        if not refs:
            raise ValueError((key,"Missing PDF evidence"))
        pages=" · ".join(f"[{v}]({k})" for k,v in refs.items())
        rows.append(f'| {key} | {d["name"]} | {", ".join(d["evidence"])} | {pages} |')
    print("# Housing evidence register\n")
    print(f'{len(rows)} schemes, {len(pdfs)} distinct PDF URLs and {sum(len(d["evidence"]) for d in CATALOG.values())} bilingual topic records including web sources.\n')
    print("Links open PDF files or specific pages. Some records rely on government web pages. "
          "This register covers selected evidence, including historical budgets and local examples. "
          "It does not establish current intake, approval or exhaustive document coverage. "
          "Consult the issuing authority before relying on amounts or deadlines.\n")
    print("| Key | Programme | Indexed topics | PDF pages |\n|---|---|---|---|")
    print("\n".join(rows))


def stage(key,path,source):
    url=urlsplit(source)
    if url.scheme!="https" or not (url.hostname or "").endswith((".gov.in",".nic.in")) or url.fragment:
        raise ValueError("Supply the official PDF URL without a page fragment")
    digest=hashlib.sha256(path.read_bytes()).hexdigest()
    result=subprocess.run(["pdftotext","-layout",str(path.resolve()),"-"],capture_output=True,check=True,timeout=120)
    pages=result.stdout.decode("utf-8").rstrip("\f").split("\f")
    for page,body in enumerate(pages,1):
        clean=" ".join(body.split())
        print(json.dumps(dict(scheme=key,source=f"{source}#page={page}",sha256=digest,
                              needs_ocr=len(clean)<60,reviewed=False,text=clean),ensure_ascii=False))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scheme",choices=CATALOG)
    parser.add_argument("--pdf",type=Path)
    parser.add_argument("--source")
    args=parser.parse_args()
    if any(vars(args).values()):
        if not all(vars(args).values()):
            parser.error("Supply --scheme, --pdf and --source together")
        stage(args.scheme,args.pdf,args.source)
    else:
        audit()
