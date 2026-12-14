use serde_json::{Value, Map};
use std::path::{Path, PathBuf};
pub type Result<T> = std::result::Result<T, String>;
pub enum Database {
    Sqlite(rusqlite::Connection, PathBuf),
    #[cfg(feature="sqlserver")]
    SqlServer(super::database::sqlserver::Server),
}
#[cfg(feature="sqlserver")]
pub mod sqlserver;
impl Database {
    pub fn open(path: &Path) -> Result<Self> {
        let c=rusqlite::Connection::open(path).map_err(|e|e.to_string())?;
        c.execute_batch("PRAGMA foreign_keys=ON; PRAGMA journal_mode=WAL; PRAGMA synchronous=FULL; PRAGMA busy_timeout=5000;").map_err(|e|e.to_string())?;
        c.execute_batch(include_str!("../../migrations/001_initial.sql")).map_err(|e|e.to_string())?;
        c.execute("INSERT OR IGNORE INTO schema_version(version) VALUES(1)", []).map_err(|e|e.to_string())?;
        let version: i64 = c.query_row("SELECT COALESCE(MAX(version), 1) FROM schema_version", [], |r| r.get(0)).map_err(|e| e.to_string())?;
        if version < 2 {
            c.execute_batch(include_str!("../../migrations/002_enhancements.sql")).map_err(|e|e.to_string())?;
        }
        if version < 3 {
            c.execute_batch(include_str!("../../migrations/003_shop_and_purchases.sql")).map_err(|e|e.to_string())?;
        }
        Ok(Self::Sqlite(c,path.to_owned()))
    }
    pub fn rows(&mut self, sql: &str, args: &[Value]) -> Result<Vec<Value>> {
        match self {
            Self::Sqlite(c,_) => {
                let mut stmt=c.prepare(sql).map_err(|e|e.to_string())?;
                let names: Vec<String>=stmt.column_names().iter().map(|s|s.to_string()).collect();
                let params:Vec<rusqlite::types::Value>=args.iter().map(sql_value).collect();
                let rows=stmt.query_map(rusqlite::params_from_iter(params), |r| {
                    let mut o=Map::new();
                    for (i,n) in names.iter().enumerate() {
                        use rusqlite::types::ValueRef;
                        let v=match r.get_ref(i)? { ValueRef::Null=>Value::Null, ValueRef::Integer(v)=>v.into(), ValueRef::Real(v)=>serde_json::json!(v), ValueRef::Text(v)=>String::from_utf8_lossy(v).to_string().into(), ValueRef::Blob(_)=>Value::Null };
                        o.insert(n.clone(),v);
                    }
                    Ok(Value::Object(o))
                }).map_err(|e|e.to_string())?;
                rows.collect::<std::result::Result<_,_>>().map_err(|e|e.to_string())
            }
            #[cfg(feature="sqlserver")]
            Self::SqlServer(s)=>s.rows(sql,args),
        }
    }
    pub fn exec(&mut self, sql: &str, args: &[Value]) -> Result<u64> {
        match self {
            Self::Sqlite(c,_)=>c.execute(sql,rusqlite::params_from_iter(args.iter().map(sql_value))).map(|x|x as u64).map_err(|e|e.to_string()),
            #[cfg(feature="sqlserver")]
            Self::SqlServer(s)=>s.exec(sql,args),
        }
    }
    pub fn one(&mut self, sql:&str,args:&[Value])->Result<Value> { self.rows(sql,args)?.into_iter().next().ok_or("Record not found".into()) }
    pub fn batch(&mut self, sql:&str)->Result<()> {
        match self {
            Self::Sqlite(c,_)=>c.execute_batch(sql).map_err(|e|e.to_string()),
            #[cfg(feature="sqlserver")]
            Self::SqlServer(s)=>s.batch(sql),
        }
    }
    pub fn begin(&mut self)->Result<()> { match self { Self::Sqlite(..)=>self.batch("BEGIN IMMEDIATE"), #[cfg(feature="sqlserver")] Self::SqlServer(..)=>self.batch("SET XACT_ABORT ON; SET TRANSACTION ISOLATION LEVEL SERIALIZABLE; BEGIN TRANSACTION") } }
    pub fn commit(&mut self)->Result<()> { self.batch("COMMIT") }
    pub fn rollback(&mut self) { let _=self.batch("ROLLBACK"); }
    pub fn kind(&self)->&str { match self { Self::Sqlite(..)=>"SQLite", #[cfg(feature="sqlserver")] Self::SqlServer(..)=>"SQL Server" } }
    pub fn backup(&mut self, dest:&Path)->Result<()> {
        match self {
            Self::Sqlite(c,_)=> c.backup(rusqlite::DatabaseName::Main, dest, None).map_err(|e|e.to_string()),
            #[cfg(feature="sqlserver")]
            Self::SqlServer(s)=>s.backup(dest),
        }
    }
    pub fn restore(&mut self, source:&Path)->Result<()> {
        match self {
            Self::Sqlite(c,_)=>{
                let check=rusqlite::Connection::open_with_flags(source,rusqlite::OpenFlags::SQLITE_OPEN_READ_ONLY).map_err(|e|e.to_string())?;
                let ok:String=check.query_row("PRAGMA integrity_check",[],|r|r.get(0)).map_err(|e|e.to_string())?;
                if ok!="ok" { return Err("Backup integrity validation failed".into()); }
                let v:i64=check.query_row("SELECT MAX(version) FROM schema_version",[],|r|r.get(0)).map_err(|_|"Not an Offline POS database".to_string())?;
                if !(1..=3).contains(&v) { return Err("Backup schema version is not supported".into()); }
                let fk:bool=check.prepare("PRAGMA foreign_key_check").map_err(|e|e.to_string())?.query([]).map_err(|e|e.to_string())?.next().map_err(|e|e.to_string())?.is_some();
                if fk { return Err("Backup contains invalid references".into()); }
                for table in ["users","sales","products","sale_items","settings","stock_movements","refunds"] { check.prepare(&format!("SELECT * FROM {table}")).map_err(|_|format!("Backup is missing {table}"))?; }
                drop(check);
                c.restore(rusqlite::DatabaseName::Main,source,None::<fn(rusqlite::backup::Progress)>).map_err(|e|e.to_string())?;
                let restored_ver: i64 = c.query_row("SELECT COALESCE(MAX(version), 1) FROM schema_version", [], |r| r.get(0)).map_err(|e| e.to_string())?;
                if restored_ver < 2 {
                    c.execute_batch(include_str!("../../migrations/002_enhancements.sql")).map_err(|e|e.to_string())?;
                }
                if restored_ver < 3 {
                    c.execute_batch(include_str!("../../migrations/003_shop_and_purchases.sql")).map_err(|e|e.to_string())?;
                }
                Ok(())
            }
            #[cfg(feature="sqlserver")]
            Self::SqlServer(_)=>Err("SQL Server restore requires the administrator maintenance script with all registers closed.".into()),
        }
    }
}
fn sql_value(v:&Value)->rusqlite::types::Value { use rusqlite::types::Value as S; match v { Value::Null=>S::Null, Value::Bool(b)=>S::Integer(*b as i64), Value::Number(n)=>S::Integer(n.as_i64().unwrap_or(0)), Value::String(s)=>S::Text(s.clone()), _=>S::Text(v.to_string()) } }
