import wave
from pathlib import Path

import pytest

from sax2sheet.core.storage import get_or_create_project, hash_file


def _write_silence_wav(path: Path, seconds: float = 0.1) -> None:
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(44100)
        w.writeframes(b"\x00\x00" * int(44100 * seconds))


def test_same_audio_resolves_to_same_project(tmp_path, monkeypatch):
    from sax2sheet.config import settings

    monkeypatch.setattr(settings, "data_dir", tmp_path / "data")

    wav_a = tmp_path / "a.wav"
    wav_b = tmp_path / "b.wav"
    _write_silence_wav(wav_a)
    _write_silence_wav(wav_b)

    assert hash_file(wav_a) == hash_file(wav_b)

    project1 = get_or_create_project(wav_a, source_label="a.wav")
    project2 = get_or_create_project(wav_b, source_label="b.wav")

    assert project1.id == project2.id
    manifest = project1.load_manifest()
    assert manifest.stages["ingested"] is True
    # source_label from the first ingest wins; re-ingest is a cache hit, not
    # an overwrite.
    assert manifest.source_label == "a.wav"


def test_different_audio_gets_different_projects(tmp_path, monkeypatch):
    from sax2sheet.config import settings

    monkeypatch.setattr(settings, "data_dir", tmp_path / "data")

    wav_a = tmp_path / "a.wav"
    wav_b = tmp_path / "b.wav"
    _write_silence_wav(wav_a, seconds=0.1)
    _write_silence_wav(wav_b, seconds=0.2)

    project1 = get_or_create_project(wav_a, source_label="a.wav")
    project2 = get_or_create_project(wav_b, source_label="b.wav")

    assert project1.id != project2.id


def test_score_source_kind_writes_to_source_musicxml(tmp_path, monkeypatch):
    from sax2sheet.config import settings

    monkeypatch.setattr(settings, "data_dir", tmp_path / "data")

    xml = tmp_path / "piece.musicxml"
    xml.write_text("<score-partwise/>")

    project = get_or_create_project(xml, source_label="piece.musicxml", source_kind="score")

    manifest = project.load_manifest()
    assert manifest.source_kind == "score"
    assert manifest.stages["imported"] is True
    assert manifest.stages["ingested"] is False
    assert project.source_musicxml.exists()
    assert project.source_musicxml.read_text() == "<score-partwise/>"
    assert not project.source_wav.exists()


def test_old_manifest_without_source_kind_defaults_to_audio(tmp_path, monkeypatch):
    """Manifests written before source_kind existed have no such key in
    their JSON. Manifest.from_json does cls(**data), so this must not raise
    and must fall back to the "audio" default.
    """
    from sax2sheet.config import settings
    from sax2sheet.core.storage import Manifest

    monkeypatch.setattr(settings, "data_dir", tmp_path / "data")

    old_json = (
        '{"project_id": "abc123", "source_label": "old.wav", '
        '"created_at": 1.0, "stages": {"ingested": true}, "active_stem": null}'
    )
    manifest = Manifest.from_json(old_json)
    assert manifest.source_kind == "audio"
    assert manifest.stages == {"ingested": True}


@pytest.mark.parametrize("bad", ["..", r"..\..\x", "../x", "a/b", "", r"C:\x"])
def test_names_that_escape_the_project_folder_are_refused(tmp_path, monkeypatch, bad):
    from sax2sheet.config import settings
    from sax2sheet.core.storage import InvalidName, Project, load_project

    monkeypatch.setattr(settings, "data_dir", tmp_path / "data")

    with pytest.raises(InvalidName):
        load_project(bad)
    with pytest.raises(InvalidName):
        Project("abc123").stem_wav(bad)


def test_loading_an_unknown_project_creates_nothing(tmp_path, monkeypatch):
    from sax2sheet.config import settings
    from sax2sheet.core.storage import load_project

    monkeypatch.setattr(settings, "data_dir", tmp_path / "data")

    assert load_project("nosuchproject") is None
    assert not (settings.projects_dir / "nosuchproject").exists()
