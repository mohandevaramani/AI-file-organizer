import pytest
from app.db import (
    create_subject,
    list_subjects,
    add_subcategory,
    rename_subcategory,
    delete_subcategory,
    delete_subject
)
from app.ollama_client import is_local_endpoint, is_port_open
from app.main import (
    create_preview,
    add_subj_subcategory,
    edit_subj_subcategory,
    remove_subj_subcategory
)
from app.schemas import (
    PreviewRequest,
    SubcategoryAdd,
    SubcategoryRename
)

def test_subcategory_crud():
    # 1. Create a subject
    subj = create_subject("Robotics Testing", ["Kinematics", "ROS"])
    subj_id = subj["id"]
    try:
        assert "Kinematics" in subj["subcategories"]
        assert "ROS" in subj["subcategories"]

        # 2. Add subcategory via API endpoint
        res = add_subj_subcategory(subj_id, SubcategoryAdd(subcategory="Sensors & Lidar"))
        assert res["ok"] is True
        subj_entry = next(s for s in list_subjects() if s["id"] == subj_id)
        assert "Sensors & Lidar" in subj_entry["subcategories"]

        # 3. Rename subcategory
        res = edit_subj_subcategory(
            subj_id,
            SubcategoryRename(old_name="ROS", new_name="ROS2 Middleware")
        )
        assert res["ok"] is True
        subj_entry = next(s for s in list_subjects() if s["id"] == subj_id)
        assert "ROS2 Middleware" in subj_entry["subcategories"]
        assert "ROS" not in subj_entry["subcategories"]

        # 4. Delete subcategory
        res = remove_subj_subcategory(subj_id, "Kinematics")
        assert res["ok"] is True
        subj_entry = next(s for s in list_subjects() if s["id"] == subj_id)
        assert "Kinematics" not in subj_entry["subcategories"]
        assert "ROS2 Middleware" in subj_entry["subcategories"]
        assert "Sensors & Lidar" in subj_entry["subcategories"]
    finally:
        delete_subject(subj_id)

def test_ollama_local_endpoint_detection():
    # Local loopbacks
    assert is_local_endpoint("http://127.0.0.1:11434") is True
    assert is_local_endpoint("http://localhost:11434") is True
    assert is_local_endpoint("http://[::1]:11434") is True
    assert is_local_endpoint("http://0.0.0.0:11434") is True

    # Remote / non-local endpoints
    assert is_local_endpoint("http://192.168.1.100:11434") is False
    assert is_local_endpoint("http://10.0.0.5:11434") is False
    assert is_local_endpoint("https://api.openai.com/v1") is False
    assert is_local_endpoint("https://my-ollama-cloud.com") is False

def test_fast_port_probe_offline():
    # Port 49151 on loopback is almost certainly closed; probe should return False in < 0.3s
    assert is_port_open("127.0.0.1", 49151, timeout=0.1) is False

def test_duplicate_grouping_in_preview(tmp_path):
    f1 = tmp_path / "original.txt"
    f2 = tmp_path / "copy_1.txt"
    f3 = tmp_path / "copy_2.txt"
    f4 = tmp_path / "unique.txt"

    f1.write_text("IDENTICAL CONTENT FOR TESTING DUPLICATE HASHING", encoding="utf-8")
    f2.write_text("IDENTICAL CONTENT FOR TESTING DUPLICATE HASHING", encoding="utf-8")
    f3.write_text("IDENTICAL CONTENT FOR TESTING DUPLICATE HASHING", encoding="utf-8")
    f4.write_text("TOTALLY UNIQUE CONTENT", encoding="utf-8")

    prev = create_preview(PreviewRequest(
        source=str(tmp_path),
        mode="subject",
        detect_duplicates=True
    ))

    assert prev["file_count"] == 4
    assert prev["duplicate_count"] == 3

    dupes = [f for f in prev["files"] if f["duplicate"]]
    assert len(dupes) == 3

    # Primary duplicate file has no duplicate_of, while secondary copies reference primary
    with_dup_of = [f for f in dupes if f.get("duplicate_of")]
    assert len(with_dup_of) == 2

    non_dupes = [f for f in prev["files"] if not f["duplicate"]]
    assert len(non_dupes) == 1
    assert non_dupes[0]["old_name"] == "unique.txt"

def test_legacy_autodiscover_setting_migrated():
    from pydantic import ValidationError
    from app.db import get_connection, run_migrations, get_setting, set_setting

    set_setting("default_mode", "autodiscover")
    conn = get_connection()
    try:
        run_migrations(conn)
    finally:
        conn.close()
    assert get_setting("default_mode") == "subject"

    with pytest.raises(ValidationError):
        PreviewRequest(source=".", mode="autodiscover")  # type: ignore[arg-type]
