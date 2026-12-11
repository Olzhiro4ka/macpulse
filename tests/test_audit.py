import plistlib

from macpulse.metrics import app_identity, is_system_executable


def test_history_rejects_ids_outside_sqlite_integer_range(client):
    assert client.get(f"/api/history/{2**63}/processes").status_code == 422


def test_bundle_metadata_must_be_a_local_regular_plist(tmp_path):
    contents = tmp_path / "Fixture.app" / "Contents"
    contents.mkdir(parents=True)
    plist = contents / "Info.plist"
    source = tmp_path / "outside.plist"
    source.write_bytes(plistlib.dumps({"CFBundleName": "External"}))
    plist.symlink_to(source)
    assert app_identity(str(contents / "MacOS" / "linked")) == ("Fixture", None)
    plist.unlink()
    plist.write_bytes(plistlib.dumps({"CFBundleName": "Verified", "CFBundleIdentifier": "test.id"}))
    assert app_identity(str(contents / "MacOS" / "regular")) == ("Verified", "test.id")


def test_platform_executables_are_protected():
    for path in ("/System/Library/test", "/usr/bin/ssh-agent", "/usr/libexec/task"):
        assert is_system_executable(path)
    assert not is_system_executable("/opt/homebrew/bin/test")
