//! ネットワークアダプターの一覧をOSから取得する（Win32の層。unsafeはここにもある。1つずつ`// SAFETY:`を付ける）。選び方はcoreの`adapter_pick`。
//!
//! `GetAdaptersAddresses`でIPv4のアドレスを持つアダプターを取得し、アドレスごとに`Adapter`を作る。
//! 呼ぶのはネットワークを開くスレッド（`bind = auto`の解決・LANのホストが相手の接続を待つ）だけ。
//! ゲームのスレッドでは呼ばない（確保とカーネルの呼び出しがある）。

use std::net::Ipv4Addr;

use higanr_core::adapter_pick::Adapter;
use windows_sys::Win32::Foundation::ERROR_BUFFER_OVERFLOW;
use windows_sys::Win32::NetworkManagement::IpHelper::{
    GAA_FLAG_INCLUDE_GATEWAYS, GAA_FLAG_SKIP_ANYCAST, GAA_FLAG_SKIP_DNS_SERVER,
    GAA_FLAG_SKIP_MULTICAST, GetAdaptersAddresses, IP_ADAPTER_ADDRESSES_LH,
    IP_ADAPTER_ADDRESSES_XP, IP_ADAPTER_GATEWAY_ADDRESS_LH, IP_ADAPTER_UNICAST_ADDRESS_LH,
};
use windows_sys::Win32::NetworkManagement::Ndis::IfOperStatusUp;
use windows_sys::Win32::Networking::WinSock::{
    AF_INET, IpDadStatePreferred, SOCKADDR_IN, SOCKET_ADDRESS,
};

/// 最初に渡す書き込み先の大きさ（バイト）。足りなければOSが必要な大きさを返すので取得し直す。
const START_BYTES: u32 = 16 * 1024;
/// 取得し直す回数の上限（アダプターが増えた直後の競合に備える）。
const RETRIES: usize = 4;
/// リストをたどる数の上限（壊れた一覧で終わらなくならないように）。
const WALK_MAX: usize = 512;
/// `Description`と`FriendlyName`を読む長さの上限（UTF-16の単位）。
const DESCRIPTION_MAX: usize = 256;

/// IPv4のアドレスを持つアダプターをアドレスごとに返す。取得できなければ理由の文を返す。
pub fn list() -> Result<Vec<Adapter>, String> {
    let mut flags = GAA_FLAG_SKIP_ANYCAST | GAA_FLAG_SKIP_MULTICAST | GAA_FLAG_SKIP_DNS_SERVER;
    if crate::win::os_version().is_some_and(|os| os.major >= 6) {
        flags |= GAA_FLAG_INCLUDE_GATEWAYS;
    }
    let mut bytes = START_BYTES;
    for _ in 0..RETRIES {
        // 8バイト境界に確保する（`IP_ADAPTER_ADDRESSES_LH`はu64を含む）。
        let mut buf = vec![0u64; (bytes as usize).div_ceil(8)];
        let mut size = bytes;
        // SAFETY: `buf`は`size`バイト以上の書き込み先で、8バイト境界。AF_INET = IPv4 だけ・予約はNULL。戻りの`size`はOSが必要な大きさを書く。
        let r = unsafe {
            GetAdaptersAddresses(
                u32::from(AF_INET),
                flags,
                core::ptr::null(),
                buf.as_mut_ptr().cast::<IP_ADAPTER_ADDRESSES_LH>(),
                &mut size,
            )
        };
        if r == ERROR_BUFFER_OVERFLOW {
            bytes = size.max(bytes + 1024);
            continue;
        }
        if r != 0 {
            return Err(format!(
                "アダプターの一覧を取得できません（GetAdaptersAddresses が {r}）"
            ));
        }
        // SAFETY: 成功したので、`buf`の先頭から`Next`でたどる連結リストが`buf`の中に作られている（OSが書いた。`buf`はこの関数の間生きる）。
        return Ok(unsafe { collect(buf.as_ptr().cast::<IP_ADAPTER_ADDRESSES_XP>()) });
    }
    Err("アダプターの一覧を取得できません（書き込み先の大きさが決まりません）".to_string())
}

/// 連結リスト全体をたどって`Adapter`にする。
///
/// # Safety
/// `first`は`GetAdaptersAddresses`が成功して書いた先頭（またはNULL）で、それが指す領域全体が呼び出しの間有効。
unsafe fn collect(first: *const IP_ADAPTER_ADDRESSES_XP) -> Vec<Adapter> {
    let mut out = Vec::new();
    let mut p = first;
    for _ in 0..WALK_MAX {
        if p.is_null() {
            break;
        }
        // SAFETY: XP SP2 以降で共通の先頭部分だけを参照する。拡張部分は Length を見て読む。
        let a = unsafe { &*p };
        // SAFETY: 同上。要素の中のポインター（Description・アドレスの連結リスト）は同じ領域の中を指す。
        unsafe { push_adapter(p, &mut out) };
        p = a.Next;
    }
    out
}

/// 1つのアダプターのIPv4アドレスごとに`Adapter`を足す。
///
/// # Safety
/// `p`は有効な要素。指す先の`Description`・`FriendlyName`・`FirstUnicastAddress`・`FirstGatewayAddress`は、NULLかOSが書いた有効な領域を指す。
unsafe fn push_adapter(p: *const IP_ADAPTER_ADDRESSES_XP, out: &mut Vec<Adapter>) {
    // SAFETY: p は XP SP2 以降で共通の先頭部分を含む。
    let a = unsafe { &*p };
    // SAFETY: 約束どおり`Description`はNULLか終端つきのUTF-16。
    let description = unsafe { read_wide(a.Description) };
    // SAFETY: 同上（`FriendlyName`）。
    let name = unsafe { read_wide(a.FriendlyName) };
    let mut oui = [0u8; 3];
    if a.PhysicalAddressLength >= 3 {
        oui.copy_from_slice(&a.PhysicalAddress[..3]);
    }
    // SAFETY: 先頭の Length は全バージョンにある。XP にはゲートウェイとメトリックが無い。
    let len = unsafe { a.Anonymous.Anonymous.Length as usize };
    let extended = len >= std::mem::offset_of!(IP_ADAPTER_ADDRESSES_LH, Ipv6Metric);
    let (gateway, metric) = if extended {
        let ext = p.cast::<IP_ADAPTER_ADDRESSES_LH>();
        // SAFETY: Length は Ipv4Metric の末尾以上。後ろのフィールドは読まない。
        unsafe {
            (
                has_ipv4_gateway((*ext).FirstGatewayAddress),
                (*ext).Ipv4Metric,
            )
        }
    } else {
        (false, 0)
    };
    let mut u = a.FirstUnicastAddress;
    for _ in 0..WALK_MAX {
        if u.is_null() {
            break;
        }
        // SAFETY: NULLでなければOSが書いた有効な要素。
        let e = unsafe { &*u };
        // SAFETY: `Address`の`lpSockaddr`はNULLか`iSockaddrLength`バイトの有効な領域。
        if let Some(ip) = unsafe { ipv4_of(&e.Address) } {
            // x86 では XP の末尾のパディングと OnLinkPrefixLength が重なる。
            // SAFETY: 共通の Length を読み、親のバージョンと両方を確認する。
            let len = unsafe { e.Anonymous.Anonymous.Length as usize };
            let prefix = if extended
                && len > std::mem::offset_of!(IP_ADAPTER_UNICAST_ADDRESS_LH, OnLinkPrefixLength)
            {
                // SAFETY: 1 バイトのフィールドが Length の範囲内にある。
                unsafe { (*u.cast::<IP_ADAPTER_UNICAST_ADDRESS_LH>()).OnLinkPrefixLength }
            } else {
                0
            };
            out.push(Adapter {
                description: description.clone(),
                name: name.clone(),
                prefix,
                if_type: a.IfType,
                oui,
                up: a.OperStatus == IfOperStatusUp,
                preferred: e.DadState == IpDadStatePreferred,
                ip,
                gateway,
                metric,
            });
        }
        u = e.Next;
    }
}

/// IPv4のゲートウェイを持つかどうか（IPv6のゲートウェイだけなら偽）。
///
/// # Safety
/// `g`はNULLか有効な連結リスト。
unsafe fn has_ipv4_gateway(mut g: *mut IP_ADAPTER_GATEWAY_ADDRESS_LH) -> bool {
    for _ in 0..WALK_MAX {
        if g.is_null() {
            return false;
        }
        // SAFETY: NULLでなければOSが書いた有効な要素。
        let e = unsafe { &*g };
        // SAFETY: `Address`はNULLか有効な領域を指す。
        if unsafe { ipv4_of(&e.Address) }.is_some() {
            return true;
        }
        g = e.Next;
    }
    false
}

/// `SOCKET_ADDRESS`がIPv4のアドレスならそれを返す。
///
/// # Safety
/// `s.lpSockaddr`はNULLか、`s.iSockaddrLength`バイトの有効な領域を指す。
unsafe fn ipv4_of(s: &SOCKET_ADDRESS) -> Option<Ipv4Addr> {
    if s.lpSockaddr.is_null() || (s.iSockaddrLength as usize) < core::mem::size_of::<SOCKADDR_IN>()
    {
        return None;
    }
    // SAFETY: NULLでなく、`SOCKADDR_IN`以上の長さがある（上でチェックした）。ファミリーは先頭の2バイトで、`SOCKADDR`から読める。
    let family = unsafe { (*s.lpSockaddr.cast_const()).sa_family };
    if family != AF_INET {
        return None;
    }
    // SAFETY: ファミリーがAF_INETで、長さは`SOCKADDR_IN`以上。
    let sin = unsafe { &*s.lpSockaddr.cast_const().cast::<SOCKADDR_IN>() };
    // SAFETY: `IN_ADDR`の共用体は4バイトの`S_addr`（ネットワークの並び）。どの見方で読んでもよい。
    let raw = unsafe { sin.sin_addr.S_un.S_addr };
    Some(Ipv4Addr::from(raw.to_ne_bytes()))
}

/// 終端つきのUTF-16を文字列にする（NULLなら空。長すぎれば`DESCRIPTION_MAX`単位で切る）。
///
/// # Safety
/// `p`はNULLか、0で終わるか`DESCRIPTION_MAX`単位以上続く有効な領域を指す。
unsafe fn read_wide(p: *const u16) -> String {
    if p.is_null() {
        return String::new();
    }
    let mut units = Vec::new();
    for i in 0..DESCRIPTION_MAX {
        // SAFETY: 約束どおり0に当たるまで（または上限まで）読み取り可能。
        let u = unsafe { *p.add(i) };
        if u == 0 {
            break;
        }
        units.push(u);
    }
    String::from_utf16_lossy(&units)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn xp_records_ignore_later_fields_even_when_the_unicast_size_matches() {
        let mut address = SOCKADDR_IN::default();
        address.sin_family = AF_INET;
        address.sin_addr.S_un.S_addr = u32::from_ne_bytes([192, 168, 0, 3]);
        let mut unicast = IP_ADAPTER_UNICAST_ADDRESS_LH::default();
        unicast.Anonymous.Anonymous.Length = size_of::<IP_ADAPTER_UNICAST_ADDRESS_LH>() as u32;
        unicast.OnLinkPrefixLength = 24;
        unicast.Address = SOCKET_ADDRESS {
            lpSockaddr: (&raw mut address).cast(),
            iSockaddrLength: size_of::<SOCKADDR_IN>() as i32,
        };
        unicast.DadState = IpDadStatePreferred;
        let mut adapter = IP_ADAPTER_ADDRESSES_LH::default();
        adapter.FirstUnicastAddress = &raw mut unicast;
        adapter.OperStatus = IfOperStatusUp;
        adapter.IfType = 6;
        adapter.Ipv4Metric = 7;
        for (len, prefix, metric) in [
            (size_of::<IP_ADAPTER_ADDRESSES_XP>(), 0, 0),
            (size_of::<IP_ADAPTER_ADDRESSES_LH>(), 24, 7),
        ] {
            adapter.Anonymous1.Anonymous.Length = len as u32;
            // SAFETY: 上の構造体とアドレスはこの呼び出し中有効。各 Next は NULL。
            let entries = unsafe { collect((&raw const adapter).cast()) };
            assert_eq!(entries.len(), 1);
            let a = &entries[0];
            assert!(a.is_lan_candidate());
            assert_eq!((a.prefix, a.metric), (prefix, metric));
        }
    }

    /// 値はPCごとに違うので形（取得できること・loopbackの扱い）だけ見る。
    #[test]
    fn the_os_list_comes_back_with_ipv4_entries_and_loopback_counts_as_virtual() {
        let list = list().expect("OS の一覧が引ける");
        let loopback: Vec<&Adapter> = list.iter().filter(|a| a.ip.is_loopback()).collect();
        assert!(!loopback.is_empty(), "loopback の項目が無い: {list:?}");
        for a in &list {
            assert!(
                !a.ip.is_multicast() && !a.ip.is_unspecified() && !a.ip.is_broadcast(),
                "{a:?}"
            );
        }
        for a in loopback {
            assert!(a.is_virtual(), "loopback は仮想: {a:?}");
            assert!(!a.is_lan_candidate(), "{a:?}");
        }
        println!("アダプターの IPv4 アドレス: {} 件", list.len());
    }
}
