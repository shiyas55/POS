use crate::database::Result;

pub fn rounded(n: i128, d: i128) -> Result<i64> {
    if n < 0 || d <= 0 {
        return Err("Invalid amount".into());
    }
    i64::try_from((n + d / 2) / d).map_err(|_| "Amount exceeds supported range".into())
}

pub fn amount(price: i64, quantity: i64) -> Result<i64> {
    if !(0..=100_000_000_000).contains(&price) || !(1..=1_000_000_000).contains(&quantity) {
        return Err("Price or quantity is outside the supported range".into());
    }
    rounded(price as i128 * quantity as i128, 1000)
}

pub fn percent(amount: i64, bp: i64) -> Result<i64> {
    if !(0..=10000).contains(&bp) {
        return Err("Percentage must be between 0 and 100".into());
    }
    rounded(amount as i128 * bp as i128, 10000)
}

pub fn tax_inclusive(total: i64, bp: i64) -> Result<(i64, i64)> {
    if !(0..=10000).contains(&bp) {
        return Err("Invalid tax rate".into());
    }
    let net = rounded(total as i128 * 10000, 10000 + bp as i128)?;
    Ok((net, total - net))
}

pub fn tax_exclusive(net: i64, bp: i64) -> Result<(i64, i64)> {
    if !(0..=10000).contains(&bp) {
        return Err("Invalid tax rate".into());
    }
    let tax = percent(net, bp)?;
    let total = net
        .checked_add(tax)
        .ok_or("Tax calculation exceeds supported range")?;
    Ok((tax, total))
}
