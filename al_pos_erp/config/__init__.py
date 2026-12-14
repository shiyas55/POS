"""Django configuration package for AL POS ERP."""

try:
    import pymysql  # type: ignore

    pymysql.install_as_MySQLdb()
    if getattr(pymysql, "version_info", (0,)) < (2, 2, 7):
        pymysql.version_info = (2, 2, 7, "final", 0)
        pymysql.__version__ = "2.2.7"
except ImportError:
    pass
