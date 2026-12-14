use super::*;
use tiberius::{Client, Config, Query, ColumnType};
use tokio::net::TcpStream;
use tokio_util::compat::{Compat, TokioAsyncWriteCompatExt};
pub struct Server { runtime:tokio::runtime::Runtime, client:Client<Compat<TcpStream>>, database:String }
impl Server {
    pub fn connect(connection:&str)->Result<Self> {
        let runtime=tokio::runtime::Builder::new_current_thread().enable_all().build().map_err(|e|e.to_string())?;
        let config=Config::from_ado_string(connection).map_err(|e|e.to_string())?;
        let client=runtime.block_on(async {
            let tcp=TcpStream::connect(config.get_addr()).await.map_err(|e|e.to_string())?;
            tcp.set_nodelay(true).map_err(|e|e.to_string())?;
            Client::connect(config,tcp.compat_write()).await.map_err(|e|e.to_string())
        })?;
        let mut s=Self{runtime,client,database:String::new()};
        s.database=s.rows("SELECT DB_NAME() AS name",&[])?[0]["name"].as_str().unwrap_or("").to_string();
        if !s.database.chars().all(|c| c.is_ascii_alphanumeric() || c=='_') { return Err("Use an alphanumeric database name".into()); }
        s.batch(include_str!("../../migrations/001_sqlserver.sql"))?;
        s.batch(include_str!("../../migrations/002_sqlserver.sql"))?;
        s.batch(include_str!("../../migrations/003_sqlserver.sql"))?;
        Ok(s)
    }
    fn query<'a>(sql:&str,args:&[Value])->Query<'a> {
        let mut count=0; let sql=sql.chars().map(|c| if c=='?' {count+=1;format!("@P{count}")} else {c.to_string()}).collect::<String>();
        let mut q=Query::new(sql);
        for v in args { match v { Value::Null=>q.bind(None::<String>), Value::Bool(v)=>q.bind(*v as i64), Value::Number(v)=>q.bind(v.as_i64().unwrap_or(0)), Value::String(v)=>q.bind(v.clone()), _=>q.bind(v.to_string()) } }
        q
    }
    pub fn rows(&mut self,sql:&str,args:&[Value])->Result<Vec<Value>> {
        let q=Self::query(sql,args);
        self.runtime.block_on(async {
            let rows=q.query(&mut self.client).await.map_err(|e|e.to_string())?.into_first_result().await.map_err(|e|e.to_string())?;
            let mut out=vec![];
            for r in rows { let mut m=Map::new(); for (i,c) in r.columns().iter().enumerate() {
                let val=match c.column_type() {
                    ColumnType::Int8=>r.try_get::<i64,_>(i).ok().flatten().map(Value::from),
                    ColumnType::Int4=>r.try_get::<i32,_>(i).ok().flatten().map(Value::from),
                    ColumnType::Int2=>r.try_get::<i16,_>(i).ok().flatten().map(Value::from),
                    ColumnType::Bit=>r.try_get::<bool,_>(i).ok().flatten().map(|v|Value::from(v as i64)),
                    _=>r.try_get::<&str,_>(i).ok().flatten().map(Value::from),
                }.unwrap_or(Value::Null);m.insert(c.name().into(),val);
            } out.push(Value::Object(m)); } Ok(out)
        })
    }
    pub fn exec(&mut self,sql:&str,args:&[Value])->Result<u64> { let q=Self::query(sql,args); self.runtime.block_on(async {q.execute(&mut self.client).await.map(|r|r.total()).map_err(|e|e.to_string())}) }
    pub fn batch(&mut self,sql:&str)->Result<()> {self.runtime.block_on(async {self.client.simple_query(sql).await.map_err(|e|e.to_string())?.into_results().await.map_err(|e|e.to_string())?;Ok(())})}
    pub fn backup(&mut self,dest:&Path)->Result<()> {let p=dest.to_str().ok_or("Invalid path")?; self.exec(&format!("BACKUP DATABASE [{}] TO DISK = ? WITH COPY_ONLY, CHECKSUM",self.database),&[p.into()])?;Ok(())}
}
