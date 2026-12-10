"""The master database tool, imported from the repo layout (masterdb/masterdb.py) or from a flat folder
where masterdb.py sits next to the mailsync package."""
try:
    from masterdb import masterdb as mdb          # repo layout
except ImportError:                                # flat layout: masterdb.py beside mailsync/
    import masterdb as mdb                         # type: ignore

__all__ = ["mdb"]
