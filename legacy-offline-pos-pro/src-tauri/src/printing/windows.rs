use crate::database::Result;
use std::{ffi::c_void,ptr};
type Handle=*mut c_void;
#[repr(C)] struct DocInfo {name:*mut u16,output:*mut u16,datatype:*mut u16}
#[link(name="winspool")] extern "system" {
 fn OpenPrinterW(name:*mut u16,handle:*mut Handle,defaults:*mut c_void)->i32;
 fn ClosePrinter(handle:Handle)->i32;
 fn StartDocPrinterW(handle:Handle,level:u32,info:*const DocInfo)->u32;
 fn EndDocPrinter(handle:Handle)->i32;
 fn StartPagePrinter(handle:Handle)->i32;
 fn EndPagePrinter(handle:Handle)->i32;
 fn WritePrinter(handle:Handle,buf:*const c_void,count:u32,written:*mut u32)->i32;
 fn AbortPrinter(handle:Handle)->i32;
}
pub fn send(printer:&str,bytes:&[u8])->Result<()> {
 if printer.contains('\0'){return Err("Invalid printer name".into());}
 let mut name:Vec<u16>=printer.encode_utf16().chain(Some(0)).collect();let mut title:Vec<u16>="Offline POS Pro\0".encode_utf16().collect();let mut raw:Vec<u16>="RAW\0".encode_utf16().collect();
 unsafe {let mut h=ptr::null_mut();if OpenPrinterW(name.as_mut_ptr(),&mut h,ptr::null_mut())==0{return Err(std::io::Error::last_os_error().to_string());}
 let info=DocInfo{name:title.as_mut_ptr(),output:ptr::null_mut(),datatype:raw.as_mut_ptr()};
 let result=(||{if StartDocPrinterW(h,1,&info)==0||StartPagePrinter(h)==0{return Err(std::io::Error::last_os_error().to_string());}let mut written=0;if WritePrinter(h,bytes.as_ptr().cast(),bytes.len() as u32,&mut written)==0||written!=bytes.len() as u32{return Err("Printer did not accept the complete job".into());}if EndPagePrinter(h)==0||EndDocPrinter(h)==0{return Err(std::io::Error::last_os_error().to_string());}Ok(())})();if result.is_err(){AbortPrinter(h);}ClosePrinter(h);result}
}
