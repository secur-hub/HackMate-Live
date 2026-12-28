// La riga di usb-porte.py (MSI MS-7817, 8086:8c31) letta dal codice vero del caricatore di Anathema.
use anathema_xboot::usbmap::*;

#[test]
fn riga_b85() {
    let testo = std::fs::read_to_string(std::env::var("HML_USBMAP").unwrap()).unwrap();
    let k = parse_keep_list(&testo, 0, 0x14, 0, 0x8086, 0x8c31).expect("riga non letta");
    let numeri: Vec<u8> = k.iter().map(|p| p.port).collect();
    assert_eq!(numeri, [1, 2, 3, 4, 5, 6, 7, 9, 10, 11, 12, 16, 17, 20, 21]);
    assert!(k.iter().all(|p| p.connector == if p.port >= 9 { Some(3) } else { None }));
    assert!(parse_keep_list(&testo, 0, 0x14, 0, 0x8086, 0xa12f).is_none(), "gli altri chipset non cambiano");
    let protos = [ProtoRange { major: 2, first: 1, count: 15 }, ProtoRange { major: 3, first: 16, count: 6 }];
    let mappa = select_ports(&protos, &[], Some(&k), &[3, 4, 17], &mut |s| println!("{s}")).unwrap();
    assert_eq!(mappa.iter().map(|p| p.port).collect::<Vec<_>>(), numeri);
    assert_eq!(mappa.iter().filter(|p| p.usb3).count(), 4);
}
