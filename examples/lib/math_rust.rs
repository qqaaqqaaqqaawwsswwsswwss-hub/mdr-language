#[no_mangle]
pub extern "C" fn cube(x: f64) -> f64 { x * x * x }
#[no_mangle]
pub extern "C" fn power(x: f64, n: f64) -> f64 { x.powf(n) }
