from pathlib import Path
from app.organizer import safe_rooted_path, classify, safe_name

def test_safe_path_stays_under_root(tmp_path):
    root=tmp_path/"allowed"; root.mkdir()
    child=root/"child"; child.mkdir()
    assert safe_rooted_path(str(child),root)==child.resolve()

def test_path_traversal_rejected(tmp_path):
    root=tmp_path/"allowed"; root.mkdir()
    outside=tmp_path/"outside"; outside.mkdir()
    try: safe_rooted_path(str(outside),root)
    except ValueError: assert True
    else: assert False

def test_smart_name_keeps_extension():
    p=Path("notes.pdf")
    assert safe_name(p,"Maths",True)=="Maths_notes.pdf"
