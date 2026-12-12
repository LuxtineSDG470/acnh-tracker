"""Release validation groups, kept outside the production image."""

GROUPS = (
    "catalog", "collections", "dashboard", "clock_and_daily",
    "data_management", "infrastructure", "spreadsheet", "variations", "artwork_archives", "entity_schema", "typed_codec", "encoded_source", "entity_relationships", "encoded_artwork", "card_presentation", "query_presentation", "encoding_equivalence", "encoded_catalog", "reference_store",
)


def load_tests(loader, standard_tests, pattern):
    """Expose every named group to unittest without filename prefixes."""
    standard_tests.addTests(loader.loadTestsFromNames(
        [f"{__name__}.{group}" for group in GROUPS]
    ))
    return standard_tests
