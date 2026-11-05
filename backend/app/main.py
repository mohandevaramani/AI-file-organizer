from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pathlib import Path
from uuid import uuid4, UUID
from datetime import datetime, timezone
from collections import defaultdict
import json, shutil, os
from .config import ALLOWED_ROOT
from .schemas import PreviewRequest, ApplyRequest, UndoRequest
from .organizer import safe_rooted_path, scan_folder, classify, safe_name, sha256, CATEGORY_BY_EXT

app=FastAPI(title="SortWise API", version="1.0.0", description="Local-first file organizer API")
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173","http://127.0.0.1:5173"], allow_credentials=True, allow_methods=["*"], allow_headers=["*"])
PREVIEWS={}
SESSIONS={}
DATA_DIR=Path.home()/".sortwise"
DATA_DIR.mkdir(exist_ok=True)

@app.get("/api/health")
def health():
    return {"ok":True,"allowed_root":str(ALLOWED_ROOT),"root_exists":ALLOWED_ROOT.exists()}

@app.get("/api/files")
def list_files(source: str):
    try: folder=safe_rooted_path(source, ALLOWED_ROOT)
    except ValueError as e: raise HTTPException(400,str(e))
    files=[]
    for p,st in scan_folder(folder,[]):
        files.append({"name":p.name,"relative_path":str(p.relative_to(folder)),"size":st.st_size,"extension":p.suffix.lower()})
    return {"source":str(folder),"count":len(files),"files":files}

@app.post("/api/organize/preview")
def preview(req: PreviewRequest):
    try: folder=safe_rooted_path(req.source, ALLOWED_ROOT)
    except ValueError as e: raise HTTPException(400,str(e))
    files=[]; hashes=defaultdict(list)
    for p,st in scan_folder(folder,req.excluded_extensions):
        subject,confidence=classify(p)
        target=(CATEGORY_BY_EXT.get(p.suffix.lower(),"Other") if req.mode=="type" else subject)
        if req.mode=="ai" and target==subject and "/" in CATEGORY_BY_EXT.get(p.suffix.lower(),""):
            target=CATEGORY_BY_EXT[p.suffix.lower()]
        suggested=safe_name(p,subject,req.smart_rename)
        digest=sha256(p) if req.detect_duplicates else None
        if digest: hashes[digest].append(str(p.relative_to(folder)))
        files.append({"relative_path":str(p.relative_to(folder)),"old_name":p.name,"new_name":suggested,"target_folder":target if req.auto_folders else ".","size":st.st_size,"confidence":confidence,"subject":subject,"duplicate":False})
    for same in hashes.values():
        if len(same)>1:
            for f in files:
                if f["relative_path"] in same: f["duplicate"]=True
    pid=str(uuid4())
    PREVIEWS[pid]={"source":str(folder),"files":files,"created_at":datetime.now(timezone.utc).isoformat()}
    return {"preview_id":pid,"source":str(folder),"file_count":len(files),"folder_count":len(set(f["target_folder"] for f in files)),"duplicate_count":sum(f["duplicate"] for f in files),"files":files}

@app.post("/api/organize/apply")
def apply(req: ApplyRequest):
    if not req.confirm: raise HTTPException(400,"Set confirm=true after reviewing the preview.")
    plan=PREVIEWS.pop(req.preview_id,None)
    if not plan: raise HTTPException(404,"Preview expired or not found.")
    root=Path(plan["source"]); session_id=str(uuid4()); moves=[]
    try:
        for item in plan["files"]:
            src=(root/item["relative_path"]).resolve()
            if root not in src.parents or not src.exists(): continue
            target_dir=(root/item["target_folder"]).resolve()
            if target_dir!=root and root not in target_dir.parents: raise ValueError("Invalid target folder.")
            target_dir.mkdir(parents=True,exist_ok=True)
            dest=(target_dir/item["new_name"]).resolve()
            if target_dir not in dest.parents and dest.parent!=target_dir: raise ValueError("Invalid destination.")
            if dest.exists(): dest=dest.with_name(f"{dest.stem}_{uuid4().hex[:6]}{dest.suffix}")
            if src==dest: continue
            shutil.move(str(src),str(dest))
            moves.append({"from":str(src),"to":str(dest)})
        manifest={"session_id":session_id,"source":str(root),"created_at":datetime.now(timezone.utc).isoformat(),"moves":moves}
        (DATA_DIR/f"{session_id}.json").write_text(json.dumps(manifest,indent=2))
        SESSIONS[session_id]=manifest
        return {"session_id":session_id,"moved":len(moves),"moves":moves}
    except Exception as e:
        # Roll back already completed moves if the batch fails.
        for move in reversed(moves):
            try:
                Path(move["from"]).parent.mkdir(parents=True,exist_ok=True)
                shutil.move(move["to"],move["from"])
            except OSError: pass
        raise HTTPException(500,f"Organization failed; rollback attempted: {e}")

@app.get("/api/history")
def history():
    rows=[]
    for p in DATA_DIR.glob("*.json"):
        try:
            data=json.loads(p.read_text())
            rows.append({"session_id":data["session_id"],"created_at":data["created_at"],"source":data["source"],"moved":len(data["moves"])})
        except Exception: continue
    return sorted(rows,key=lambda x:x["created_at"],reverse=True)

@app.post("/api/history/undo")
def undo(req: UndoRequest):
    try: uuid4_type = UUID(req.session_id)
    except (ValueError, AttributeError): raise HTTPException(400,"Invalid session ID.")
    manifest_path=DATA_DIR/f"{uuid4_type}.json"
    if not manifest_path.exists(): raise HTTPException(404,"Session not found.")
    data=json.loads(manifest_path.read_text()); restored=0; errors=[]
    for move in reversed(data["moves"]):
        src=Path(move["to"]); dest=Path(move["from"])
        try:
            if not src.exists(): continue
            dest.parent.mkdir(parents=True,exist_ok=True)
            if dest.exists(): dest=dest.with_name(f"{dest.stem}_restored_{uuid4().hex[:5]}{dest.suffix}")
            shutil.move(str(src),str(dest)); restored+=1
        except OSError as e: errors.append(str(e))
    manifest_path.unlink(missing_ok=True)
    return {"restored":restored,"errors":errors}

@app.get("/api/search")
def search(q: str, source: str):
    try: root=safe_rooted_path(source,ALLOWED_ROOT)
    except ValueError as e: raise HTTPException(400,str(e))
    needle=q.lower(); out=[]
    for p,st in scan_folder(root,[]):
        if needle in p.name.lower() or needle in classify(p)[0].lower():
            out.append({"name":p.name,"relative_path":str(p.relative_to(root)),"size":st.st_size,"subject":classify(p)[0]})
        if len(out)>=50: break
    return {"results":out}

@app.get("/api/rules")
def get_rules():
    p=DATA_DIR/"rules.json"
    return json.loads(p.read_text()) if p.exists() else []

@app.put("/api/rules")
def save_rules(rules:list[dict]):
    (DATA_DIR/"rules.json").write_text(json.dumps(rules,indent=2))
    return {"saved":len(rules)}
