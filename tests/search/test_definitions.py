from freshrubric.postings import JobPosting
from freshrubric.search import definitions
from freshrubric.search.keys import OpenAIConnection

OPENAI = OpenAIConnection(url="https://oai-acme.openai.azure.com", key="k-one")


def test_the_index_holds_posting_fields_and_never_the_html() -> None:
    fields = {f.name: f for f in definitions.build_index(OPENAI).fields}
    copied = set(fields) - {"key", "vector"}
    assert copied <= set(JobPosting.model_fields)
    assert "description_html" not in fields
    assert {"title", "company", "locations", "url", "description_text"} <= copied
    assert [name for name, f in fields.items() if f.key] == ["key"]


def test_long_text_is_searchable_but_not_filterable() -> None:
    # A filterable field fails on text over 32 KB.
    fields = {f.name: f for f in definitions.build_index(OPENAI).fields}
    for name in ("description_text", "company_about"):
        assert fields[name].searchable
        assert not fields[name].filterable
        assert not fields[name].facetable
        assert not fields[name].sortable


def test_vectors_are_small_and_kept_once() -> None:
    index = definitions.build_index(OPENAI)
    [vector] = [f for f in index.fields if f.name == "vector"]
    assert vector.vector_search_dimensions == 512
    assert vector.stored is False
    assert vector.retrievable is False


def test_searches_and_postings_use_the_same_embedding_model() -> None:
    index = definitions.build_index(OPENAI)
    assert index.vector_search is not None
    [vectorizer] = index.vector_search.vectorizers or []
    asked = vectorizer.as_dict()["azureOpenAIParameters"]
    embed = definitions.build_skillset(OPENAI).skills[-1].as_dict()
    for setting in ("resourceUri", "deploymentId", "modelName", "apiKey"):
        assert asked[setting] == embed[setting]
    assert embed["dimensions"] == 512


def test_the_embedded_text_is_never_empty_or_too_long() -> None:
    cut, embed = (s.as_dict() for s in definitions.build_skillset(OPENAI).skills)
    [text] = cut["inputs"]
    assert all(f in text["source"] for f in ("title", "company", "description_text"))
    assert cut["maximumPageLength"] == 7500
    assert cut["maximumPagesToTake"] == 1
    [text] = embed["inputs"]
    assert text["source"] == "/document/start/0"


def test_closed_postings_are_deleted_from_the_index() -> None:
    source = definitions.build_data_source("a-connection", container="freshrubric")
    rule = source.as_dict()["dataDeletionDetectionPolicy"]
    assert rule["softDeleteColumnName"] == "closed"
    assert rule["softDeleteMarkerValue"] == "true"
    # Not raw/ or state/.
    assert source.as_dict()["container"] == {"name": "freshrubric", "query": "postings"}


def test_the_indexer_reads_json_and_carries_on_past_a_bad_posting() -> None:
    indexer = definitions.build_indexer().as_dict()
    parameters = indexer["parameters"]
    assert parameters["configuration"]["parsingMode"] == "json"
    assert parameters["maxFailedItems"] == -1
    assert parameters["maxFailedItemsPerBatch"] == -1


def test_the_indexer_runs_every_night_after_the_boards_are_checked() -> None:
    schedule = definitions.build_indexer().as_dict()["schedule"]
    assert schedule["interval"] == "P1D"
    assert "T07:00:00" in schedule["startTime"]


def test_the_key_is_the_posting_id_in_a_form_azure_allows() -> None:
    mappings = definitions.build_indexer().as_dict()["fieldMappings"]
    assert [(m["sourceFieldName"], m["targetFieldName"]) for m in mappings] == [
        ("id", "key"),
        ("id", "id"),
    ]
    assert mappings[0]["mappingFunction"]["name"] == "base64Encode"
