"""What every ``Store`` must do, whatever it writes to."""

import pytest

from freshrubric.storage import Store

PATH = "postings/lever/acme/1.json"


def test_reads_back_what_was_written(store: Store) -> None:
    store.write(PATH, b'{"title": "Engineer \xe2\x80\x94 Data"}')
    assert store.read(PATH) == b'{"title": "Engineer \xe2\x80\x94 Data"}'


def test_a_missing_file_reads_as_none(store: Store) -> None:
    assert store.read(PATH) is None
    store.write(PATH, b"{}")
    assert store.read("postings/lever/acme/2.json") is None


def test_writing_again_replaces_the_content(store: Store) -> None:
    store.write(PATH, b"a longer first version")
    store.write(PATH, b"second")
    assert store.read(PATH) == b"second"


def test_compressed_bytes_are_kept_exactly(store: Store) -> None:
    data = bytes(range(256))
    store.write("raw/lever/acme/20261225T150000Z.json.gz", data)
    assert store.read("raw/lever/acme/20261225T150000Z.json.gz") == data


def test_an_escaped_name_stays_one_file(store: Store) -> None:
    store.write("postings/lever/acme/a%2Fb.json", b"escaped")
    assert store.read("postings/lever/acme/a%2Fb.json") == b"escaped"
    assert store.read("postings/lever/acme/a/b.json") is None


def test_metadata_is_accepted(store: Store) -> None:
    store.write(PATH, b"{}", metadata={"closed": "true"})
    assert store.read(PATH) == b"{}"


def test_lists_a_folder_and_the_folders_inside_it(store: Store) -> None:
    for path in ("raw/lever/acme/2", "raw/lever/acme/1", "raw/lever/acme/old/0"):
        store.write(path, b"x")
    store.write("raw/lever/acme2/1", b"x")
    store.write("raw/ashby/acme/1", b"x")
    assert store.list_files("raw/lever/acme") == (
        "raw/lever/acme/1",
        "raw/lever/acme/2",
        "raw/lever/acme/old/0",
    )


def test_a_missing_folder_has_no_files(store: Store) -> None:
    assert store.list_files("raw/lever/acme") == ()


def test_an_escaped_name_is_listed_as_it_was_written(store: Store) -> None:
    store.write("postings/lever/acme/a%2Fb.json", b"escaped")
    assert store.list_files("postings") == ("postings/lever/acme/a%2Fb.json",)


def test_a_deleted_file_is_gone_and_the_rest_stay(store: Store) -> None:
    store.write(PATH, b"{}")
    store.write("postings/lever/acme/10.json", b"{}")
    store.delete(PATH)
    assert store.read(PATH) is None
    assert store.list_files("postings") == ("postings/lever/acme/10.json",)


def test_deleting_a_missing_file_is_fine(store: Store) -> None:
    store.delete(PATH)
    assert store.read(PATH) is None


@pytest.mark.parametrize(
    "path", ["", "/etc/x", "a//b", "a/", "../x", "a/../../x", "a/./b", "a\\b"]
)
def test_unsafe_paths_are_refused(store: Store, path: str) -> None:
    with pytest.raises(ValueError, match="path"):
        store.write(path, b"x")
    with pytest.raises(ValueError, match="path"):
        store.read(path)
    with pytest.raises(ValueError, match="path"):
        store.list_files(path)
    with pytest.raises(ValueError, match="path"):
        store.delete(path)
