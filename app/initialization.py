"""Shared database and catalog initialization for startup and full restoration."""
from .database import init_db, reconcile_rewards
from .seed import install_bundled_data
from .encoded_catalog import refresh_index, transition_path
from . import spreadsheet, optional_collections


def initialize_installation(db_path, data_dir):
    """Apply schema migrations, seed catalogs, and resolve rewards in that order.

    Preserve the existing provider-specific migrations and idempotent inserts.
    The caller owns logging, request locking and restoration rollback.
    """
    init_db(db_path)
    transition_path(db_path,encoded=False)
    result=install_bundled_data(db_path,data_dir)
    spreadsheet.install(db_path)
    optional_collections.install(db_path)
    reconcile_rewards(db_path)
    refresh_index(db_path)
    return result
