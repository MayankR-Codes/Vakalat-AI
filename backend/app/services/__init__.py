"""Load the vector stack only when a caller requests it."""

__all__ = ["VectorStoreService", "get_vector_store_service"]


def __getattr__(name):
    if name in __all__:
        from . import vector_store
        return getattr(vector_store, name)
    raise AttributeError(name)
