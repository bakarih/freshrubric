"""What the search service is told to build (ADR-0009).

An indexer reads each stored posting from Blob Storage, a skillset turns the start of
its text into a vector, and the index holds both.
"""

from datetime import UTC, datetime, timedelta
from typing import Final

from azure.search.documents.indexes.models import (
    AzureOpenAIEmbeddingSkill,
    AzureOpenAIVectorizer,
    AzureOpenAIVectorizerParameters,
    FieldMapping,
    FieldMappingFunction,
    HnswAlgorithmConfiguration,
    IndexingParameters,
    IndexingParametersConfiguration,
    IndexingSchedule,
    InputFieldMappingEntry,
    OutputFieldMappingEntry,
    SearchableField,
    SearchField,
    SearchFieldDataType,
    SearchIndex,
    SearchIndexer,
    SearchIndexerDataContainer,
    SearchIndexerDataSourceConnection,
    SearchIndexerSkillset,
    SimpleField,
    SoftDeleteColumnDeletionDetectionPolicy,
    SplitSkill,
    VectorSearch,
    VectorSearchProfile,
)

from freshrubric.search.keys import OpenAIConnection

# The index, data source, skillset and indexer all share this name.
NAME: Final = "postings"
VECTOR_FIELD: Final = "vector"
_MODEL: Final = "text-embedding-3-small"
_DIMENSIONS: Final = 512
# Under the model's 8,000-token limit even in Japanese (ADR-0009b).
_EMBEDDED_CHARACTERS: Final = 7500
_VECTOR_PROFILE: Final = "vectors"
_VECTOR_ALGORITHM: Final = "hnsw"
_VECTORIZER: Final = "azure-openai"
# 07:00 UTC, an hour after the job boards are checked (ADR-0012f). A date in the past
# only sets the time of day.
_FIRST_NIGHT: Final = datetime(2026, 12, 1, 7, tzinfo=UTC)
# Title and company come first, so there's text to embed without a description.
_EMBEDDED_TEXT: Final = (
    "=$(/document/title) + '\n' + $(/document/company) + '\n' + "
    "$(/document/description_text)"
)


def build_index(openai: OpenAIConnection) -> SearchIndex:
    """Describe the index: one entry per posting.

    Args:
        openai: The Azure OpenAI account that turns searches into vectors.

    Returns:
        The index definition. It holds a key.
    """
    text = SearchFieldDataType.STRING
    date = SearchFieldDataType.DATE_TIME_OFFSET
    return SearchIndex(
        name=NAME,
        fields=[
            SimpleField(name="key", type=text, key=True),
            SimpleField(name="id", type=text, filterable=True),
            SimpleField(name="board", type=text, filterable=True),
            SearchableField(name="title"),
            SearchableField(name="company", filterable=True),
            SearchableField(name="department"),
            SearchableField(name="team"),
            SearchableField(name="locations", collection=True, filterable=True),
            SimpleField(name="workplace_type", type=text, filterable=True),
            SimpleField(name="employment_type", type=text, filterable=True),
            SimpleField(name="posted_at", type=date, filterable=True),
            SimpleField(name="updated_at", type=date, filterable=True),
            SimpleField(name="retrieved_at", type=date, filterable=True),
            SimpleField(name="url", type=text),
            SearchableField(name="description_text"),
            SearchableField(name="company_about"),
            SearchField(
                name=VECTOR_FIELD,
                type="Collection(Edm.Single)",
                searchable=True,
                retrievable=False,
                stored=False,
                vector_search_dimensions=_DIMENSIONS,
                vector_search_profile_name=_VECTOR_PROFILE,
            ),
        ],
        vector_search=VectorSearch(
            algorithms=[HnswAlgorithmConfiguration(name=_VECTOR_ALGORITHM)],
            profiles=[
                VectorSearchProfile(
                    name=_VECTOR_PROFILE,
                    algorithm_configuration_name=_VECTOR_ALGORITHM,
                    vectorizer_name=_VECTORIZER,
                )
            ],
            vectorizers=[
                AzureOpenAIVectorizer(
                    vectorizer_name=_VECTORIZER,
                    parameters=AzureOpenAIVectorizerParameters(
                        resource_url=openai.url,
                        deployment_name=_MODEL,
                        model_name=_MODEL,
                        api_key=openai.key,
                    ),
                )
            ],
        ),
    )


def build_data_source(
    connection_string: str, *, container: str
) -> SearchIndexerDataSourceConnection:
    """Describe where the postings are, and which ones count as deleted.

    Args:
        connection_string: The storage account's connection string.
        container: The container the postings are in.

    Returns:
        The data source definition. It holds a key.
    """
    return SearchIndexerDataSourceConnection(
        name=NAME,
        type="azureblob",
        connection_string=connection_string,
        container=SearchIndexerDataContainer(name=container, query="postings"),
        # Has to be there from the first run, or closed jobs stay forever (ADR-0007b).
        data_deletion_detection_policy=SoftDeleteColumnDeletionDetectionPolicy(
            soft_delete_column_name="closed", soft_delete_marker_value="true"
        ),
    )


def build_skillset(openai: OpenAIConnection) -> SearchIndexerSkillset:
    """Describe how a posting becomes a vector: take the start of it, then embed that.

    Args:
        openai: The Azure OpenAI account to use.

    Returns:
        The skillset definition. It holds a key.
    """
    return SearchIndexerSkillset(
        name=NAME,
        skills=[
            SplitSkill(
                name="start-of-posting",
                context="/document",
                text_split_mode="pages",
                maximum_page_length=_EMBEDDED_CHARACTERS,
                maximum_pages_to_take=1,
                inputs=[InputFieldMappingEntry(name="text", source=_EMBEDDED_TEXT)],
                outputs=[
                    OutputFieldMappingEntry(name="textItems", target_name="start")
                ],
            ),
            AzureOpenAIEmbeddingSkill(
                name="embed",
                context="/document",
                resource_url=openai.url,
                deployment_name=_MODEL,
                model_name=_MODEL,
                dimensions=_DIMENSIONS,
                api_key=openai.key,
                inputs=[
                    InputFieldMappingEntry(name="text", source="/document/start/0")
                ],
                outputs=[
                    OutputFieldMappingEntry(name="embedding", target_name=VECTOR_FIELD)
                ],
            ),
        ],
    )


def build_indexer() -> SearchIndexer:
    """Describe the indexer. It runs every night, and a command can too (ADR-0012f).

    Returns:
        The indexer definition.
    """
    return SearchIndexer(
        name=NAME,
        data_source_name=NAME,
        skillset_name=NAME,
        target_index_name=NAME,
        schedule=IndexingSchedule(interval=timedelta(days=1), start_time=_FIRST_NIGHT),
        parameters=IndexingParameters(
            # One bad posting mustn't keep the others out. Failures are reported.
            max_failed_items=-1,
            max_failed_items_per_batch=-1,
            configuration=IndexingParametersConfiguration(
                parsing_mode="json", query_timeout=None
            ),
        ),
        field_mappings=[
            FieldMapping(
                source_field_name="id",
                target_field_name="key",
                # An index key can't hold the colons in a posting's id.
                mapping_function=FieldMappingFunction(
                    name="base64Encode",
                    parameters={"useHttpServerUtilityUrlTokenEncode": False},
                ),
            ),
            # Mapping a field by hand turns off its automatic mapping.
            FieldMapping(source_field_name="id", target_field_name="id"),
        ],
        output_field_mappings=[
            FieldMapping(
                source_field_name=f"/document/{VECTOR_FIELD}",
                target_field_name=VECTOR_FIELD,
            )
        ],
    )
